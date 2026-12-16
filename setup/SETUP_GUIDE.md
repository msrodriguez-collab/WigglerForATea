# Raspberry Pi I2S Microphone and Speech-to-Text Setup

This guide covers the Adafruit SPH0645 I2S MEMS microphone breakout and
Raspberry Pi OS. Other microphone breakouts may have different pin labels or
requirements; check their documentation before wiring.

The earlier version of this guide gave incorrect GPIO and overlay instructions.
Do not use the older `I2S_TROUBLESHOOTING.md` or `i2s_diagnostics.sh`: they
still contain those incorrect instructions.

## 1. Wire the microphone

Shut down the Pi and disconnect its power before connecting or moving wires.
For the SPH0645 breakout, use these connections:

| Microphone pin | Raspberry Pi connection |
| --- | --- |
| 3V | 3.3V, physical pin 1 |
| GND | Ground, physical pin 6 |
| BCLK | GPIO18, physical pin 12 |
| LRCL / LRCLK | GPIO19, physical pin 35 |
| DOUT | GPIO20, physical pin 38 |
| SEL | Ground, for the left channel |

These are BCM GPIO numbers, not physical pin numbers. The microphone's DOUT
connects to the Pi's I2S **input**, not its output. See the
[Adafruit wiring guide](https://learn.adafruit.com/adafruit-i2s-mems-microphone-breakout/raspberry-pi-wiring-test)
for a diagram.

## 2. Configure the sound card

On the Pi, edit the boot configuration:

```bash
sudo nano /boot/firmware/config.txt
```

On older Raspberry Pi OS installations the active file may instead be
`/boot/config.txt`. Use the active configuration file for your installation.

If you followed the previous guide, comment out the lines it suggested by
putting `#` in front of them:

```ini
#dtoverlay=i2s-gpio
#dtoverlay=i2s-gpio18-27-17-24
```

Leave unrelated configuration alone. Under an existing `[all]` section, or in
a new `[all]` section at the end of the file, add:

```ini
[all]
dtoverlay=googlevoicehat-soundcard
```

Avoid adding a duplicate if the overlay is already enabled. Save with
Ctrl+X, Y, Enter, then reboot:

```bash
sudo reboot
```

The overlay configures a sound card; the microphone itself is not a
plug-and-play device. A listed card alone does not prove that the microphone is
connected or recording correctly.

## 3. Check and test recording

Install the ALSA utilities if needed:

```bash
sudo apt update
sudo apt install alsa-utils
arecord -l
```

Look for a capture card named something like `voicehat`. Note its card and
device numbers. If `arecord` reports no capture hardware, see Troubleshooting
below; do not assume card 1 is correct.

With the card number and device number from `arecord -l`, record a test. For
example, if it lists **card 1, device 0**, run:

```bash
arecord -D plughw:1,0 -c 1 -r 48000 -f S32_LE -t wav -d 5 -V mono -v test.wav
aplay test.wav
```

Replace `1,0` with your own card and device numbers. Speak while recording and
listen through a configured playback device, or copy the WAV file to another
computer. Adafruit notes that this overlay uses a fixed 48 kHz hardware rate;
`plughw` permits ALSA to perform format conversion when needed. If the file
is silent, check wiring and the SEL channel before trying speech recognition.

The existing `soundtest.py` only reporting “Recording successful” does not
prove that non-silent audio was captured. The updated test script prints the
default input device and signal levels, and saves `mic_test.wav`. Speak near
the microphone while it records; a peak of `0` means the captured samples are
all zero. A low nonzero peak can indicate a wrong input, quiet audio, or wiring
issues.

For comparison, inspect PortAudio's inputs and default device:

```bash
python -c "import sounddevice as sd; print('Default:', sd.default.device); print(sd.query_devices())"
```

If the default input isn't the I2S/VoiceHAT capture device, pass that device's
PortAudio index to `I2SMicrophoneRecorder(device=INDEX)`. Do not use the ALSA
card number as the PortAudio index. You can also isolate the hardware from
Python by recording with the ALSA `arecord` command above and checking that
file's signal level.

## 4. Set up Python

Modern Raspberry Pi OS protects its system Python environment. Install project
packages in a virtual environment instead of using `sudo pip` or
`--break-system-packages`:

```bash
sudo apt update
sudo apt install python3-venv python3-pip python3-dev portaudio19-dev libportaudio2 libsndfile1 espeak-ng libespeak1
cd "/path/to/your/Final Project"
python3 -m venv env
source env/bin/activate
python -m pip install -r setup/requirements.txt
```

Replace the example path with the actual project directory. Activate the
environment again in each new terminal with `source env/bin/activate`.
`setup/requirements.txt` includes the Python packages used by the project,
including the optional Google Cloud Speech and Vosk backends, arm demos, and
Blinka setup script. The default local Whisper backend also requires
the separately installed executable and model described below. Google Cloud
Speech requires credentials; Vosk requires a model. Enable I2C for the I2C
hardware drivers. Raspberry Pi GPIO and PWM access also requires compatible
hardware and OS configuration.

## 5. Install local Whisper

`interface/recording_sound.py` uses
[whisper.cpp](https://github.com/ggml-org/whisper.cpp) for local speech
recognition. The server and model run on the Pi; after
downloading the model, transcription does not call an API or require an
internet connection.
The `tiny.en` model is a smaller English-only starting point; larger models may
improve accuracy but require more memory and processing time.

Install the build tools and compile whisper.cpp in the project directory:

```bash
sudo apt update
sudo apt install build-essential cmake git
cd "/path/to/your/Final Project"
git clone https://github.com/ggml-org/whisper.cpp.git
cd whisper.cpp
cmake -B build -DWHISPER_BUILD_SERVER=ON
cmake --build build -j2
```

Download the English tiny model. This is a one-time download:

```bash
bash ./models/download-ggml-model.sh tiny.en
cd ..
```

The script expects the default files at:

```text
whisper.cpp/build/bin/whisper-server
whisper.cpp/models/ggml-tiny.en.bin
```

The application starts `whisper-server` as a local child process, waits for its
model to load, and reuses it for each transcription. It binds only to
`127.0.0.1` and is stopped when the Python process exits.

Activate the Python environment and run the recording/transcription script:

```bash
source env/bin/activate
python interface/recording_sound.py
```

The script resamples the 48 kHz recording to mono 16 kHz PCM for Whisper.
To use another model or server location, set `WHISPER_MODEL` or
`WHISPER_CPP_SERVER`, respectively, before running the script. `tiny.en` is for
English; use a multilingual GGML model and adjust the language option in the
script if you need another language.

### Using `interface/recording_sound.py`

The recorder uses the system's default PortAudio input, as `soundtest.py`
does. It no longer guesses a PortAudio index from `arecord -l`—ALSA card
numbers and PortAudio device indices are different. To choose another input,
list devices with:

```bash
python -c "import sounddevice as sd; print(sd.query_devices())"
```

Then pass the listed **PortAudio index**. The recorder defaults to 48 kHz,
matching the working `soundtest.py` and the I2S sound-card setup:

```python
recorder = I2SMicrophoneRecorder(sample_rate=48000, device=2)
```

`interface/recording_sound.py` uses the same default-input capture call and
48 kHz rate as the working `soundtest.py`, then resamples audio to mono 16 kHz
for local Whisper. The default backend is `whisper`; Google Cloud Speech remains an
optional cloud backend. Vosk is also retained as an optional backend for
existing project scripts. Its model and recognizer remain loaded in the Python
process and the recognizer is reset between recordings.

## Troubleshooting

- **No capture card:** Confirm that the correct config file contains an
  uncommented `dtoverlay=googlevoicehat-soundcard` in an applicable section,
  reboot, and run `arecord -l` again. Check available overlays with
  `ls /boot/firmware/overlays/googlevoicehat-soundcard.dtbo`. The overlay may
  be missing on some installations. Other sound overlays or GPIO use can
  conflict; investigate before changing unrelated settings.
- **Missing `/proc/device-tree/overlays`:** Its absence does not prove a
  boot-time overlay failed to load. Do not use it as an overlay success test.
- **Card appears but audio is silent:** Power down before checking the
  connections, including SEL to ground. Verify the microphone is powered and
  that you selected its capture card rather than a playback device.
- **`arecord` fails:** Check the reported card and device numbers and use the
  `plughw` command above. Check the exact error before changing formats.
- **Python installation fails:** Ensure the virtual environment is active and
  use `python -m pip`. For a “no matching distribution” error, note the
  package name, Python version (`python --version`), and architecture
  (`uname -m`); compatibility varies by package and platform. System packages
  installed with `apt` are not normally visible inside a default venv.
- **Local Whisper not found:** Confirm the server and model are in the paths
  shown above, or set `WHISPER_CPP_SERVER` and `WHISPER_MODEL` to their actual
  paths.
- **Whisper build or transcription is slow:** Use the `tiny.en` model and build
  with fewer parallel jobs (for example `cmake --build build -j1`) if the Pi
  runs low on memory.
- **Still stuck:** Collect `cat /proc/device-tree/model`, `cat /etc/os-release`,
  `arecord -l`, and the relevant uncommented overlay lines from the active
  config file. Avoid sharing unrelated private configuration.

## References

- [Adafruit SPH0645 Raspberry Pi wiring and test](https://learn.adafruit.com/adafruit-i2s-mems-microphone-breakout/raspberry-pi-wiring-test)
- [Raspberry Pi configuration documentation](https://www.raspberrypi.com/documentation/computers/config_txt.html)
- [whisper.cpp](https://github.com/ggml-org/whisper.cpp)
- [Vosk speech recognition](https://alphacephei.com/vosk/)
