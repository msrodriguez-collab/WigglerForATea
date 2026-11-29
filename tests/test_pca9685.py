import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class FakeI2C:
    def __init__(self, scl, sda):
        self.scl = scl
        self.sda = sda
        self.closed = False

    def deinit(self):
        self.closed = True


class FakePCA9685Device:
    def __init__(self, i2c, address):
        self.i2c = i2c
        self.address = address
        self.frequency = None
        self.channels = [types.SimpleNamespace(duty_cycle=0) for _ in range(16)]
        self.closed = False

    def deinit(self):
        self.closed = True


board_module = types.ModuleType("board")
board_module.SCL = object()
board_module.SDA = object()

busio_module = types.ModuleType("busio")
busio_module.I2C = FakeI2C

adafruit_pca9685_module = types.ModuleType("adafruit_pca9685")
adafruit_pca9685_module.PCA9685 = FakePCA9685Device

module_path = Path(__file__).resolve().parent.parent / "components" / "pca9685.py"
spec = importlib.util.spec_from_file_location("pca9685_test_module", module_path)
pca_module = importlib.util.module_from_spec(spec)
with patch.dict(
    sys.modules,
    {
        "board": board_module,
        "busio": busio_module,
        "adafruit_pca9685": adafruit_pca9685_module,
    },
):
    spec.loader.exec_module(pca_module)


class PCA9685Tests(unittest.TestCase):
    def setUp(self):
        self.board = pca_module.PCA9685(frequency=1000)

    def test_configures_requested_rgb_and_motor_frequency(self):
        self.assertEqual(self.board.frequency, 1000)
        self.assertEqual(self.board.device.frequency, 1000)

    def test_led_sets_rgb_channels_from_hex_color(self):
        led = self.board.put_led(0, 1, 2)

        led.set_color(0xFF0000)

        self.assertEqual(self.board.read_duty_cycle(0), 0xFFFF)
        self.assertEqual(self.board.read_duty_cycle(1), 0)
        self.assertEqual(self.board.read_duty_cycle(2), 0)

    def test_led_rejects_invalid_colors_and_reused_channels(self):
        with self.assertRaises(ValueError):
            self.board.put_led(0, 0, 2)
        with self.assertRaises(ValueError):
            self.board.put_led(0, 1, 16)
        with self.assertRaises(ValueError):
            self.board.put_led(0, 1, 2).set_color(0x1000000)
        with self.assertRaises(TypeError):
            self.board.put_led(0, 1, 2).set_color("#FFFFFF")

    def test_motor_speed_is_a_percentage_duty_cycle(self):
        motor = self.board.put_motor(6)

        motor.set_speed(50)

        self.assertEqual(self.board.read_duty_cycle(6), 32768)
        motor.set_speed(0)
        self.assertEqual(self.board.read_duty_cycle(6), 0)
        motor.set_speed(100)
        self.assertEqual(self.board.read_duty_cycle(6), 0xFFFF)

    def test_motor_rejects_out_of_range_speed(self):
        motor = self.board.put_motor(6)

        with self.assertRaises(ValueError):
            motor.set_speed(-1)
        with self.assertRaises(ValueError):
            motor.set_speed(101)

    def test_motor_raw_duty_cycle_uses_base_validation(self):
        motor = self.board.put_motor(6)

        motor.set_duty_cycle(12345)

        self.assertEqual(self.board.read_duty_cycle(6), 12345)
        with self.assertRaises(ValueError):
            motor.set_duty_cycle(65536)

    def test_add_servo_returns_servo_attached_to_base_board(self):
        servo_board = pca_module.PCA9685(address=0x41)
        servo = servo_board.add_servo(channel=3)

        self.assertIsInstance(servo, pca_module.PCA9685Servo)
        servo.set_angle(90)
        self.assertEqual(servo_board.read_duty_cycle(3), 4915)

    def test_add_servo_rejects_non_50_hz_board(self):
        with self.assertRaisesRegex(ValueError, "50 Hz"):
            self.board.add_servo(channel=3)


if __name__ == "__main__":
    unittest.main()
