"""
Audio recording and speech-to-text conversion using Adafruit I2S MEMS microphone on Raspberry Pi.
Uses ALSA drivers and sounddevice for hardware audio input.
"""

import atexit
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid

import numpy as np
import sounddevice as sd
import soundfile as sf

WHISPER_SAMPLE_RATE = 16000
VOSK_SAMPLE_RATE = 16000


class I2SMicrophoneRecorder:
    """
    Handles recording audio from an Adafruit I2S MEMS microphone on Raspberry Pi.
    
    Uses PortAudio's default input device unless a PortAudio device index is
    explicitly provided. This is intentionally different from ALSA card
    numbering; use `sounddevice.query_devices()` to find PortAudio indices.

    For the Adafruit SPH0645 breakout, the usual Raspberry Pi wiring is
    BCLK -> GPIO18, LRCLK -> GPIO19, and DOUT -> GPIO20. Configure its sound
    card in Raspberry Pi OS separately; see SETUP_GUIDE.md.
    """
    
    def __init__(self, sample_rate=48000, device=None, channels=1):
        """
        Initialize the I2S microphone recorder.
        
        Args:
            sample_rate (int): Sample rate in Hz (default: 48000 Hz)
            device (int or str): PortAudio input device index or name. None uses
                the system default input, as in soundtest.py.
            channels (int): Number of audio channels (default: 1 for mono)
        """
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if channels <= 0:
            raise ValueError("channels must be positive")

        self.sample_rate = sample_rate
        self.channels = channels
        self.device = device

        if device is None:
            default_device = sd.default.device[0]
            print("Using PortAudio's default input device.")
            if default_device is None or default_device < 0:
                print("Available input devices:")
                for index, info in enumerate(sd.query_devices()):
                    if info["max_input_channels"] > 0:
                        print(f"  {index}: {info['name']}")
            else:
                info = sd.query_devices(default_device)
                print(f"  {default_device}: {info['name']}")
        else:
            info = sd.query_devices(device)
            if info["max_input_channels"] < channels:
                raise ValueError(
                    f"Input device {device!r} supports only "
                    f"{info['max_input_channels']} channel(s)"
                )
            print(f"Using PortAudio input device {device}: {info['name']}")

        print(f"I2S microphone initialized:")
        print(f"  Sample rate: {sample_rate} Hz")
        print(f"  Channels: {channels}")

    def record(self, duration_seconds, output_file=None, debug = False):
        """
        Record audio from the I2S microphone.
        
        Args:
            duration_seconds (float): Duration of recording in seconds
            output_file (str): Optional filename to save the recording (WAV format)
        
        Returns:
            tuple: (audio_data as numpy array, sample_rate)
        """
        if duration_seconds <= 0:
            raise ValueError("duration_seconds must be positive")

        num_samples = int(self.sample_rate * duration_seconds)
        
        print(f"\nRecording for {duration_seconds} seconds...")
        
        try:
            audio_data = sd.rec(
                num_samples,
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=np.int16,
                device=self.device
            )
            sd.wait()
        except Exception as e:
            raise RuntimeError(f"Audio capture failed: {e}") from e

        audio_int32 = audio_data.astype(np.int32)
        peak = int(np.max(np.abs(audio_int32)))
        rms = float(np.sqrt(np.mean(np.square(audio_int32, dtype=np.float64))))
        if debug:
            print(f"Input level: peak={peak}/32768, RMS={rms:.1f}/32768")
        if peak == 0:
            print(
                "Captured samples are all zero. Check the selected input device "
                "and test the microphone with arecord as described in SETUP_GUIDE.md."
            )

        audio_normalized = audio_data.astype(np.float32) / 32768.0
        print(f"Recording complete: {len(audio_normalized)} samples ({duration_seconds}s)")

        if output_file:
            sf.write(output_file, audio_normalized, self.sample_rate)
            print(f"Audio saved to: {output_file}")

        return audio_normalized, self.sample_rate


class SpeechToTextConverter:
    """
    Convert audio to text using local whisper.cpp or Google Cloud Speech.
    """
    
    def __init__(self, backend="whisper", model_path=None, whisper_server=None):
        """
        Initialize speech-to-text converter.
        
        Args:
            backend (str): "whisper" (local, default), "vosk" (local), or
                "google" (cloud).
            model_path (str or Path): Local whisper.cpp GGML model path.
            whisper_server (str or Path): whisper.cpp server executable; defaults
                to the local build or `whisper-server` on PATH.
        """
        self.backend = backend
        self._whisper_process = None
        self._whisper_server_log = None
        self._whisper_server_url = None
        
        if backend == "google":
            try:
                from google.cloud import speech_v1
                self.client = speech_v1.SpeechClient()
                print("Google Cloud Speech-to-Text initialized")
            except ImportError:
                print("Warning: google-cloud-speech not installed")
                self.client = None
        
        elif backend == "whisper":
            project_dir = Path(__file__).resolve().parents[1]
            model_value = model_path or os.environ.get("WHISPER_MODEL")
            self.model_path = Path(model_value).expanduser() if model_value else (
                project_dir / "whisper.cpp" / "models" / "ggml-tiny.en.bin"
            )
            if not self.model_path.is_file():
                raise FileNotFoundError(
                    f"Whisper model not found: {self.model_path}. "
                    "Build whisper.cpp and download a model; see SETUP_GUIDE.md, "
                    "or set WHISPER_MODEL."
                )
            self.model_path = self.model_path.resolve()

            server_value = whisper_server or os.environ.get("WHISPER_CPP_SERVER")
            if server_value:
                server_path = Path(server_value).expanduser()
                resolved_server = (
                    str(server_path.resolve())
                    if server_path.is_file()
                    else shutil.which(str(server_value))
                )
            else:
                local_server = (
                    project_dir / "whisper.cpp" / "build" / "bin" / "whisper-server"
                )
                resolved_server = (
                    str(local_server)
                    if local_server.is_file()
                    else shutil.which("whisper-server")
                )

            if not resolved_server:
                raise FileNotFoundError(
                    "whisper.cpp server not found. Build the whisper-server target "
                    "or set WHISPER_CPP_SERVER to its executable path."
                )
            self.whisper_server = resolved_server
            print(f"Local Whisper initialized with model: {self.model_path}")
            atexit.register(self.close)
            self._start_whisper_server(project_dir)
        elif backend == "vosk":
            try:
                from vosk import Model, KaldiRecognizer
                self.model = Model(lang="en-us")
                self.recognizer = KaldiRecognizer(self.model, VOSK_SAMPLE_RATE)
                print("Vosk offline speech recognition initialized")
            except ImportError:
                raise ImportError(
                    "Vosk backend selected but not installed; run `pip install vosk`"
                ) from None
        else:
            raise ValueError(f"Unsupported speech-to-text backend: {backend}")

    def _start_whisper_server(self, project_dir):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
            server_socket.bind(("127.0.0.1", 0))
            port = server_socket.getsockname()[1]

        self._whisper_server_url = f"http://127.0.0.1:{port}"
        self._whisper_server_log = tempfile.TemporaryFile()
        command = [
            self.whisper_server,
            "--model",
            str(self.model_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--language",
            "en",
            "--no-timestamps",
            "--no-gpu",
        ]
        try:
            self._whisper_process = subprocess.Popen(
                command,
                cwd=project_dir,
                stdout=self._whisper_server_log,
                stderr=subprocess.STDOUT,
            )
        except OSError as error:
            self._whisper_server_log.close()
            self._whisper_server_log = None
            raise RuntimeError(
                f"Failed to start whisper.cpp server: {error}"
            ) from error

        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if self._whisper_process.poll() is not None:
                details = self._read_whisper_server_log()
                self.close()
                raise RuntimeError(
                    "whisper.cpp server exited during startup"
                    + (f": {details}" if details else "")
                )

            try:
                with urllib.request.urlopen(
                    f"{self._whisper_server_url}/health",
                    timeout=1,
                ) as response:
                    health = json.loads(response.read())
                    if isinstance(health, dict) and health.get("status") == "ok":
                        return
            except (
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
            ):
                pass
            time.sleep(0.2)

        self._stop_whisper_server()
        details = self._read_whisper_server_log()
        self.close()
        raise TimeoutError(
            "Timed out waiting for whisper.cpp server to load its model"
            + (f": {details}" if details else "")
        )

    def _read_whisper_server_log(self):
        if self._whisper_server_log is None:
            return ""
        self._whisper_server_log.flush()
        self._whisper_server_log.seek(0)
        return self._whisper_server_log.read().decode(
            "utf-8",
            errors="replace",
        )[-4000:].strip()

    def _stop_whisper_server(self):
        process = self._whisper_process
        if process is None:
            return
        if process.poll() is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self._whisper_process = None

    def close(self):
        self._stop_whisper_server()
        if self._whisper_server_log is not None:
            self._whisper_server_log.close()
            self._whisper_server_log = None
        self._whisper_server_url = None

    def _transcribe_whisper_file(self, audio_path):
        if (
            self._whisper_process is None
            or self._whisper_process.poll() is not None
            or self._whisper_server_url is None
        ):
            raise RuntimeError("Whisper server is not running")

        boundary = uuid.uuid4().hex
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="input.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode("ascii")
        body += audio_path.read_bytes()
        body += (
            f"\r\n--{boundary}\r\n"
            'Content-Disposition: form-data; name="response_format"\r\n\r\n'
            "json\r\n"
            f"--{boundary}--\r\n"
        ).encode("ascii")
        request = urllib.request.Request(
            f"{self._whisper_server_url}/inference",
            data=body,
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                result = json.loads(response.read())
        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"Whisper server returned HTTP {error.code}"
                + (f": {details}" if details else "")
            ) from error
        except urllib.error.URLError as error:
            raise RuntimeError("Could not reach the local Whisper server") from error
        except json.JSONDecodeError as error:
            raise RuntimeError("Whisper server returned invalid JSON") from error

        transcript = result.get("text") if isinstance(result, dict) else None
        if not isinstance(transcript, str):
            raise RuntimeError("Whisper server response did not contain transcript text")
        return transcript.strip()
    
    def transcribe_google(self, audio_file):
        """
        Transcribe using Google Cloud Speech-to-Text API.
        Requires: pip install google-cloud-speech
        
        Args:
            audio_file (str): Path to audio file
        
        Returns:
            str: Transcribed text
        """
        if not self.client:
            return "Error: Google Cloud Speech client not initialized"
        
        try:
            from google.cloud.speech import RecognitionAudio, RecognitionConfig
            
            with open(audio_file, "rb") as f:
                audio_content = f.read()
            
            audio = RecognitionAudio(content=audio_content)
            sample_rate = sf.info(audio_file).samplerate
            config = RecognitionConfig(
                encoding=RecognitionConfig.AudioEncoding.LINEAR16,
                sample_rate_hertz=sample_rate,
                language_code="en-US",
            )
            
            response = self.client.recognize(config=config, audio=audio)
            
            results = []
            for result in response.results:
                results.append(result.alternatives[0].transcript)
            
            return " ".join(results)
        
        except Exception as e:
            return f"Error in Google transcription: {e}"
    
    def transcribe_whisper(self, audio_input, sample_rate=WHISPER_SAMPLE_RATE):
        """
        Transcribe audio locally using whisper.cpp.

        Args:
            audio_input (str, Path, or numpy array): WAV file or audio samples.
            sample_rate (int): Sample rate for array input; ignored for files.

        Returns:
            str: English transcript.
        """
        from math import gcd
        from scipy.signal import resample_poly

        if isinstance(audio_input, (str, Path)):
            audio, source_rate = sf.read(
                str(audio_input),
                dtype="float32",
                always_2d=True,
            )
        else:
            if sample_rate <= 0:
                raise ValueError("sample_rate must be positive")
            audio = np.asarray(audio_input, dtype=np.float32)
            source_rate = sample_rate
            if audio.ndim == 1:
                audio = audio[:, np.newaxis]
            elif audio.ndim != 2:
                raise ValueError(
                    "audio_input must be mono or have shape (frames, channels)"
                )

        if audio.shape[0] == 0:
            return ""
        if source_rate <= 0:
            raise ValueError("audio sample rate must be positive")
        if not np.isfinite(audio).all():
            raise ValueError("audio contains NaN or infinite values")

        mono = audio.mean(axis=1)
        divisor = gcd(source_rate, WHISPER_SAMPLE_RATE)
        mono_16k = resample_poly(
            mono,
            WHISPER_SAMPLE_RATE // divisor,
            source_rate // divisor,
        )

        with tempfile.TemporaryDirectory(prefix="local-whisper-") as temp_dir:
            temp_path = Path(temp_dir)
            input_path = temp_path / "input.wav"
            sf.write(input_path, mono_16k, WHISPER_SAMPLE_RATE, subtype="PCM_16")
            return self._transcribe_whisper_file(input_path)

    def transcribe_vosk(self, audio_array, sample_rate):
        """Transcribe normalized audio samples locally with Vosk."""
        from math import gcd
        import json
        from scipy.signal import resample_poly

        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        audio = np.asarray(audio_array, dtype=np.float32)
        if audio.ndim == 2:
            audio = audio.mean(axis=1)
        elif audio.ndim != 1:
            raise ValueError("audio_array must be mono or have shape (frames, channels)")
        if not audio.size:
            return ""

        divisor = gcd(sample_rate, VOSK_SAMPLE_RATE)
        audio = resample_poly(
            audio,
            VOSK_SAMPLE_RATE // divisor,
            sample_rate // divisor,
        )
        audio_int16 = np.clip(audio * 32768.0, -32768, 32767).astype("<i2")
        recognizer = self.recognizer
        segments = []
        try:
            for start in range(0, len(audio_int16), 4000):
                chunk = audio_int16[start:start + 4000]
                if recognizer.AcceptWaveform(chunk.tobytes()):
                    text = json.loads(recognizer.Result()).get("text", "")
                    if text:
                        segments.append(text)
            final_text = json.loads(recognizer.FinalResult()).get("text", "")
            if final_text:
                segments.append(final_text)
        finally:
            recognizer.Reset()
        return " ".join(segments)
    
    def transcribe(self, audio_input, sample_rate=WHISPER_SAMPLE_RATE):
        """
        Main transcription method that handles both file paths and audio arrays.
        
        Args:
            audio_input: Either a file path (str) or audio array (numpy)
        
        Returns:
            str: Transcribed text
        """
        if isinstance(audio_input, (str, Path)):
            if self.backend == "google":
                return self.transcribe_google(str(audio_input))
            if self.backend == "whisper":
                return self.transcribe_whisper(audio_input)
            if self.backend == "vosk":
                audio, sample_rate = sf.read(
                    str(audio_input),
                    dtype="float32",
                    always_2d=True,
                )
                return self.transcribe_vosk(audio, sample_rate)
            raise ValueError(f"File transcription is not supported by {self.backend}")
        
        elif isinstance(audio_input, np.ndarray):
            if self.backend == "whisper":
                return self.transcribe_whisper(audio_input, sample_rate)
            if self.backend == "vosk":
                return self.transcribe_vosk(audio_input, sample_rate)
            raise ValueError(f"Array transcription is not supported by {self.backend}")
        
        else:
            return "Invalid input type"


def main():
    """Example usage of audio recording and speech-to-text conversion."""
    
    # Use the same PortAudio default input as soundtest.py.
    recorder = I2SMicrophoneRecorder(sample_rate=48000)
    
    # Record 5 seconds of audio
    duration = 5.0
    output_filename = f"recording_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
    
    audio_data, sample_rate = recorder.record(duration, output_filename)
    
    print("\n--- Audio Recording Complete ---")
    print(f"File: {output_filename}")
    print(f"Duration: {duration}s")
    print(f"Sample Rate: {sample_rate} Hz")

    transcriber = SpeechToTextConverter(backend="whisper")
    text = transcriber.transcribe(audio_data, sample_rate=sample_rate)
    print(f"Local Whisper Transcription:\n{text}\n")


if __name__ == "__main__":
    main()
