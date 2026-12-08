import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DRIVER_PATH = PROJECT_ROOT / "components" / "pca9685.py"


def load_pca9685_module():
    board = types.ModuleType("board")
    board.SCL = object()
    board.SDA = object()
    busio = types.ModuleType("busio")
    adafruit_pca9685 = types.ModuleType("adafruit_pca9685")
    adafruit_pca9685.PCA9685 = type("PCA9685", (), {})

    spec = importlib.util.spec_from_file_location(
        "pca9685_motor_validation_test_module", DRIVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(
        sys.modules,
        {
            "board": board,
            "busio": busio,
            "adafruit_pca9685": adafruit_pca9685,
        },
    ):
        spec.loader.exec_module(module)
    return module


class PCA9685MotorValidationTests(unittest.TestCase):
    def test_invalid_motor_speed_is_rejected(self):
        pca_module = load_pca9685_module()
        motor = pca_module.PCA9685DCMotor(pca=None, channel=6)

        with self.assertRaises(ValueError):
            motor.set_speed(-1)
        with self.assertRaises(ValueError):
            motor.set_speed(101)


if __name__ == "__main__":
    unittest.main()
