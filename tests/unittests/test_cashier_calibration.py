import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, call, patch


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


class CashierWigglerTests(unittest.TestCase):
    def setUp(self):
        self.cashier = Cashier.__new__(Cashier)
        self.cashier.scale = Mock()
        self.cashier.pumps = {name: Mock() for name in ("milk", "matcha", "taro")}

    def test_recognizes_wiggler_before_individual_flavors(self):
        self.cashier.speak = Mock()
        self.cashier.listen = Mock(return_value="Wiggler with matcha please")

        self.assertEqual(self.cashier.get_flavor(), "wiggler")
        self.cashier.speak.assert_any_call("You ordered wiggler tea.")

    def test_wiggler_runs_all_pumps_together_until_cutoff(self):
        events = Mock()
        for name, pump in self.cashier.pumps.items():
            events.attach_mock(pump, name)
        self.cashier.scale.read_weight.side_effect = [20, 50, 97, 98]
        with patch("interface.cashier.time.sleep", events.sleep):
            self.cashier.pour_tea("wiggler")

        self.assertEqual(
            events.mock_calls,
            [
                call.sleep(0.4),
                call.milk.set_speed(33), call.matcha.set_speed(33),
                call.taro.set_speed(33), call.sleep(1.0),
                call.milk.set_speed(0), call.matcha.set_speed(0),
                call.taro.set_speed(0),
                call.milk.set_speed(33), call.matcha.set_speed(33),
                call.taro.set_speed(33), call.sleep(1.0),
                call.milk.set_speed(0), call.matcha.set_speed(0),
                call.taro.set_speed(0),
                call.taro.set_speed(0), call.matcha.set_speed(0),
                call.milk.set_speed(0), call.sleep(0.8),
            ],
        )

    def test_wiggler_requires_all_pumps_before_starting(self):
        del self.cashier.pumps["taro"]
        with self.assertRaisesRegex(RuntimeError, "not configured"):
            self.cashier.pour_tea("wiggler")
        for pump in self.cashier.pumps.values():
            pump.set_speed.assert_not_called()

    def test_all_pumps_are_stopped_when_start_fails(self):
        self.cashier.scale.read_weight.return_value = 20
        self.cashier.pumps["matcha"].set_speed.side_effect = [OSError("pump failed"), None]
        with patch("interface.cashier.time.sleep"), self.assertRaisesRegex(OSError, "pump failed"):
            self.cashier.pour_tea("wiggler")
        for pump in self.cashier.pumps.values():
            self.assertEqual(pump.set_speed.call_args_list[-1], call(0))

    def test_stop_failure_does_not_prevent_other_pumps_from_stopping(self):
        self.cashier.scale.read_weight.return_value = 20
        self.cashier.pumps["milk"].set_speed.side_effect = [None, OSError("stop failed"), None]
        with patch("interface.cashier.time.sleep"), self.assertRaisesRegex(OSError, "stop failed"):
            self.cashier.pour_tea("wiggler")
        for pump in self.cashier.pumps.values():
            self.assertEqual(pump.set_speed.call_args_list[-1], call(0))

    def test_wiggler_does_not_start_if_cup_is_already_full(self):
        self.cashier.scale.read_weight.return_value = 97
        with patch("interface.cashier.time.sleep"):
            self.cashier.pour_tea("wiggler")
        for pump in self.cashier.pumps.values():
            pump.set_speed.assert_not_called()

    def test_individual_flavor_still_uses_full_speed(self):
        self.cashier.scale.read_weight.side_effect = [20, 97, 97]
        with patch("interface.cashier.time.sleep"):
            self.cashier.pour_tea("milk")
        self.assertEqual(self.cashier.pumps["milk"].set_speed.call_args_list, [call(100), call(0), call(0)])
        self.cashier.pumps["matcha"].set_speed.assert_not_called()
        self.cashier.pumps["taro"].set_speed.assert_not_called()


if __name__ == "__main__":
    unittest.main()
