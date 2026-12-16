import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

recording_sound_stub = types.ModuleType("interface.recording_sound")
recording_sound_stub.I2SMicrophoneRecorder = object
recording_sound_stub.SpeechToTextConverter = object
pyttsx3_stub = types.ModuleType("pyttsx3")
pyttsx3_stub.init = lambda: None

# Calibration loading does not need the audio dependencies imported by Cashier.
with patch.dict(
    sys.modules,
    {
        "interface.recording_sound": recording_sound_stub,
        "pyttsx3": pyttsx3_stub,
    },
):
    from interface.cashier import Cashier


class FakeScale:
    def __init__(self):
        self._zero_offset = None
        self._calibration_factor = None
        self.tare_samples = None

    def tare(self, samples):
        self.tare_samples = samples
        self._zero_offset = 1234.0


class CashierCalibrationTests(unittest.TestCase):
    def test_loading_calibration_preserves_factor_sign(self):
        for calibration_factor in (131.269, -131.269):
            with self.subTest(calibration_factor=calibration_factor):
                with tempfile.TemporaryDirectory() as directory:
                    calibration_file = Path(directory) / "config.json"
                    calibration_file.write_text(
                        json.dumps(
                            {
                                "scale": {
                                    "zero_offset": -565343.3,
                                    "calibration_factor": calibration_factor,
                                    "empty_cup_pct": 4.55,
                                }
                            }
                        ),
                        encoding="utf-8",
                    )
                    scale = FakeScale()
                    cashier = Cashier.__new__(Cashier)
                    cashier.scale = scale

                    cashier._load_scale_calibration(str(calibration_file))

                self.assertEqual(scale._calibration_factor, calibration_factor)
                self.assertEqual(scale._zero_offset, 1234.0)
                self.assertEqual(scale.tare_samples, 15)
                self.assertEqual(cashier.empty_cup_pct, 4.55)


if __name__ == "__main__":
    unittest.main()
