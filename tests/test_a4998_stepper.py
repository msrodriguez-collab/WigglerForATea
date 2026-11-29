import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class FakeGPIO(types.ModuleType):
    BCM = 11
    OUT = 1

    def __init__(self):
        super().__init__("RPi.GPIO")
        self.output_calls = []

    def setmode(self, mode):
        self.mode = mode

    def setup(self, pin, mode):
        pass

    def output(self, pin, value):
        self.output_calls.append((pin, value))


rpi_module = types.ModuleType("RPi")
rpi_module.__path__ = []
gpio_module = FakeGPIO()
rpi_module.GPIO = gpio_module

module_path = (
    Path(__file__).resolve().parent.parent / "components" / "a4998_stepper.py"
)
spec = importlib.util.spec_from_file_location("a4998_stepper_test_module", module_path)
stepper_module = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"RPi": rpi_module, "RPi.GPIO": gpio_module}):
    spec.loader.exec_module(stepper_module)


class A4988DoubleStepperTests(unittest.TestCase):
    def setUp(self):
        gpio_module.output_calls.clear()
        self.driver = stepper_module.A4988_Double_Stepper(13, 5, 6, 26)
        self.motor1 = self.driver.motor1()
        self.motor2 = self.driver.motor2()

    def test_step_many_moves_selected_motor_and_tracks_degrees(self):
        with patch.object(stepper_module.time, "sleep"):
            self.motor1.step_many(90, 45)

        step_pulses = [
            call for call in gpio_module.output_calls if call == (5, 1)
        ]
        self.assertEqual(len(step_pulses), 800)
        self.assertAlmostEqual(self.motor1.get_position(), 90)
        self.assertEqual(self.motor2.get_position(), 0)

    def test_negative_motion_and_manual_steps_update_positions(self):
        with patch.object(stepper_module.time, "sleep"):
            self.motor2.step_many(-90, 45)
            self.motor1.step()

        self.assertEqual(self.motor1.get_position(), -stepper_module.DEGREES_PER_STEP)
        self.assertAlmostEqual(self.motor2.get_position(), -90)

    def test_reset_position_changes_only_the_recorded_position(self):
        with patch.object(stepper_module.time, "sleep"):
            self.motor1.step_many(90, 45)
            self.motor2.step_many(-45, 45)
        output_count = len(gpio_module.output_calls)

        self.motor1.reset_position()

        self.assertEqual(self.motor1.get_position(), 0)
        self.assertAlmostEqual(self.motor2.get_position(), -45)
        self.assertEqual(len(gpio_module.output_calls), output_count)

    def test_motor_objects_are_stable_and_step_many_rejects_bad_values(self):
        self.assertIs(self.driver.motor1(), self.motor1)
        self.assertIs(self.driver.motor2(), self.motor2)
        with patch.object(stepper_module.time, "sleep"):
            with self.assertRaises(ValueError):
                self.motor1.step_many(float("nan"), 45)
            with self.assertRaises(ValueError):
                self.motor1.step_many(90, 0)


if __name__ == "__main__":
    unittest.main()
