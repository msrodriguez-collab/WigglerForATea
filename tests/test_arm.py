import os
import unittest
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


PCA9685_ADDRESS = int(os.environ.get("PCA9685_ADDRESS", "0x40"), 16)


def find_pca9685():
    try:
        import board
        import busio
    except ImportError as exc:
        return None, f"PCA9685 hardware libraries unavailable: {exc}"

    i2c = busio.I2C(board.SCL, board.SDA)
    try:
        while not i2c.try_lock():
            pass
        devices = i2c.scan()
    except Exception as exc:
        i2c.deinit()
        return None, f"PCA9685 I2C scan failed: {exc}"
    finally:
        try:
            i2c.unlock()
        except (NameError, RuntimeError):
            pass

    i2c.deinit()
    if PCA9685_ADDRESS not in devices:
        return None, (
            f"PCA9685 not detected at I2C address "
            f"0x{PCA9685_ADDRESS:02X}"
        )
    return PCA9685_ADDRESS, None


class ArmPCA9685HardwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        address, reason = find_pca9685()
        if reason:
            raise unittest.SkipTest(reason)

        try:
            from components.pca9685 import PCA9685
            cls.board = PCA9685(address=address, frequency=50)
        except Exception as exc:
            raise unittest.SkipTest(
                f"PCA9685 detected but could not initialize: {exc}"
            )

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "board"):
            cls.board.cleanup()

    def setUp(self):
        for channel in range(16):
            self.board.set_duty_cycle(channel, 0)

    def tearDown(self):
        for channel in range(16):
            self.board.set_duty_cycle(channel, 0)

    def test_led_sets_rgb_duty_cycles(self):
        led = self.board.put_led(0, 1, 2)
        led.set_color(0xFF0000)

        self.assertGreater(self.board.read_duty_cycle(0), 0)
        self.assertEqual(self.board.read_duty_cycle(1), 0)
        self.assertEqual(self.board.read_duty_cycle(2), 0)

    def test_motor_speed_sets_duty_cycle(self):
        motor = self.board.put_motor(6)
        motor.set_speed(50)
        self.assertGreater(self.board.read_duty_cycle(6), 0)

        motor.set_speed(100)
        self.assertEqual(self.board.read_duty_cycle(6), 0xFFFF)

        motor.set_speed(0)
        self.assertEqual(self.board.read_duty_cycle(6), 0)

    def test_arm_servos_set_duty_cycles_on_channels_13_to_15(self):
        for channel, angle in zip((13, 14, 15), (60, 90, 120)):
            servo = self.board.add_servo(channel=channel)
            servo.set_angle(angle)
            self.assertGreater(self.board.read_duty_cycle(channel), 0)

    def test_invalid_motor_speed_is_rejected(self):
        motor = self.board.put_motor(6)
        with self.assertRaises(ValueError):
            motor.set_speed(-1)
        with self.assertRaises(ValueError):
            motor.set_speed(101)


if __name__ == "__main__":
    unittest.main()
