import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from interface.recording_sound import SpeechToTextConverter


class SpeechToTextConverterTests(unittest.TestCase):
    def test_whisper_server_starts_once_and_stays_running_until_close(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            model_path = Path(temp_dir) / "model.bin"
            server_path = Path(temp_dir) / "whisper-server"
            model_path.touch()
            server_path.touch()

            process = MagicMock()
            process.poll.return_value = None
            invalid_health_response = MagicMock()
            invalid_health_response.__enter__.return_value = invalid_health_response
            invalid_health_response.read.return_value = b"[]"
            health_response = MagicMock()
            health_response.__enter__.return_value = health_response
            health_response.read.return_value = b'{"status":"ok"}'

            with patch(
                "interface.recording_sound.subprocess.Popen",
                return_value=process,
            ) as start_server:
                with patch(
                    "interface.recording_sound.urllib.request.urlopen",
                    side_effect=[invalid_health_response, health_response],
                ) as health_check:
                    with patch("interface.recording_sound.time.sleep"):
                        converter = SpeechToTextConverter(
                            backend="whisper",
                            model_path=model_path,
                            whisper_server=server_path,
                        )

                    self.assertEqual(start_server.call_count, 1)
                    self.assertEqual(health_check.call_count, 2)
                    self.assertIsNotNone(converter._whisper_process)
                    converter.close()

            process.terminate.assert_called_once_with()
            process.wait.assert_called_once_with(timeout=5)

    def test_whisper_request_sends_audio_to_local_server(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            audio_path = Path(temp_dir) / "input.wav"
            audio_path.write_bytes(b"wav-data")
            converter = SpeechToTextConverter.__new__(SpeechToTextConverter)
            converter._whisper_server_url = "http://127.0.0.1:12345"
            converter._whisper_process = MagicMock()
            converter._whisper_process.poll.return_value = None

            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = b'{"text":"matcha"}'
            with patch(
                "interface.recording_sound.urllib.request.urlopen",
                return_value=response,
            ) as urlopen:
                transcript = converter._transcribe_whisper_file(audio_path)

            self.assertEqual(transcript, "matcha")
            request = urlopen.call_args.args[0]
            self.assertEqual(request.full_url, "http://127.0.0.1:12345/inference")
            self.assertIn(b'filename="input.wav"', request.data)
            self.assertIn(b"wav-data", request.data)
            self.assertIn(b"response_format", request.data)

    def test_vosk_reuses_and_resets_its_recognizer(self):
        class FakeRecognizer:
            def __init__(self):
                self.reset_count = 0

            def AcceptWaveform(self, chunk):
                assert isinstance(chunk, bytes)
                return False

            def FinalResult(self):
                return json.dumps({"text": "matcha"})

            def Reset(self):
                self.reset_count += 1

        converter = SpeechToTextConverter.__new__(SpeechToTextConverter)
        converter.recognizer = FakeRecognizer()
        audio = np.zeros(4000, dtype=np.float32)

        self.assertEqual(converter.transcribe_vosk(audio, 16000), "matcha")
        self.assertEqual(converter.transcribe_vosk(audio, 16000), "matcha")
        self.assertEqual(converter.recognizer.reset_count, 2)


if __name__ == "__main__":
    unittest.main()
