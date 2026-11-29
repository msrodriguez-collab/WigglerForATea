import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class FakeGPIO(types.ModuleType):
    BCM = 11
    OUT = 1
    IN = 0
    LOW = 0
    HIGH = 1

    def __init__(self):
        super().__init__("RPi.GPIO")
        self.mode = None
        self.setup_calls = []
        self.output_calls = []
        self.input_values = []

    def setmode(self, mode):
        self.mode = mode

    def setup(self, pin, mode, **kwargs):
        self.setup_calls.append((pin, mode, kwargs))

    def output(self, pin, value):
        self.output_calls.append((pin, value))

    def input(self, pin):
        return self.input_values.pop(0)


rpi_module = types.ModuleType("RPi")
rpi_module.__path__ = []
gpio_module = FakeGPIO()
rpi_module.GPIO = gpio_module
module_path = PROJECT_ROOT / "components" / "hcsr04.py"
spec = importlib.util.spec_from_file_location("hcsr04_test_module", module_path)
hcsr04_module = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"RPi": rpi_module, "RPi.GPIO": gpio_module}):
    spec.loader.exec_module(hcsr04_module)


class HCSR04Tests(unittest.TestCase):
    def setUp(self):
        gpio_module.mode = None
        gpio_module.setup_calls.clear()
        gpio_module.output_calls.clear()
        gpio_module.input_values.clear()
        self.sensor = hcsr04_module.HCSR04(TRIG=23, ECHO=24)

    def test_initializes_gpio_pins(self):
        self.assertEqual(gpio_module.mode, gpio_module.BCM)
        self.assertEqual(
            gpio_module.setup_calls,
            [
                (23, gpio_module.OUT, {"initial": gpio_module.LOW}),
                (24, gpio_module.IN, {}),
            ],
        )

    def test_echo_returns_distance_in_meters(self):
        gpio_module.input_values.extend((gpio_module.HIGH, gpio_module.LOW))
        with patch.object(
            hcsr04_module.time, "perf_counter", side_effect=(0.0, 0.001, 0.003)
        ), patch.object(hcsr04_module.time, "sleep"):
            distance = self.sensor.echo()

        self.assertEqual(distance, 0.34)
        self.assertEqual(
            gpio_module.output_calls,
            [(23, gpio_module.HIGH), (23, gpio_module.LOW)],
        )

    def test_echo_times_out_when_echo_never_starts(self):
        gpio_module.input_values.append(gpio_module.LOW)
        with patch.object(
            hcsr04_module.time, "perf_counter", side_effect=(0.0, 0.041)
        ), patch.object(hcsr04_module.time, "sleep"):
            with self.assertRaisesRegex(TimeoutError, "did not go high"):
                self.sensor.echo()

    def test_echo_times_out_when_echo_never_falls(self):
        gpio_module.input_values.extend((gpio_module.HIGH, gpio_module.HIGH))
        with patch.object(
            hcsr04_module.time, "perf_counter", side_effect=(0.0, 0.001, 0.027)
        ), patch.object(hcsr04_module.time, "sleep"):
            with self.assertRaisesRegex(TimeoutError, "did not go low"):
                self.sensor.echo()

    def test_wait_for_presence_retries_and_returns_distance(self):
        with patch.object(
            self.sensor, "echo", side_effect=(0.8, 0.5, 0.39)
        ) as echo, patch.object(hcsr04_module.time, "sleep") as sleep:
            distance = self.sensor.wait_for_presence()

        self.assertEqual(distance, 0.39)
        self.assertEqual(echo.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        sleep.assert_called_with(0.1)

    def test_wait_for_presence_rejects_nonpositive_options(self):
        with self.assertRaises(ValueError):
            self.sensor.wait_for_presence(max_distance=0)
        with self.assertRaises(ValueError):
            self.sensor.wait_for_presence(poll_interval=0)


if __name__ == "__main__":
    unittest.main()
