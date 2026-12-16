import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


class FakeBus:
    def __init__(self):
        self.registers = {}
        self.readings = []
        self.power_ready = True
        self.data_ready = True
        self.calibration_error = False
        self.closed = False

    def read_byte_data(self, address, register):
        value = self.registers.get(register, 0)
        if register == 0:
            value &= ~0x28
            value |= 0x08 if self.power_ready else 0
            value |= 0x20 if self.data_ready else 0
        return value

    def write_byte_data(self, address, register, value):
        if register == 2 and value & 0x04:
            value = (value & ~0x04) | (0x08 if self.calibration_error else 0)
        self.registers[register] = value

    def read_i2c_block_data(self, address, register, length):
        return self.readings.pop(0) if self.readings else [0, 0, 0]

    def close(self):
        self.closed = True


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleep_intervals = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleep_intervals.append(seconds)
        self.now += seconds


class NAU7802Tests(unittest.TestCase):
    def setUp(self):
        self.bus = FakeBus()
        smbus2 = types.ModuleType("smbus2")
        smbus2.SMBus = Mock(return_value=self.bus)
        spec = importlib.util.spec_from_file_location(
            "nau7802_test_module",
            Path(__file__).resolve().parents[2] / "components" / "nau7802.py",
        )
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"smbus2": smbus2}):
            spec.loader.exec_module(self.module)
        self.module.time = FakeClock()
        self.sensor = self.module.NAU7802()
        smbus2.SMBus.assert_called_once_with(1)

    def test_initializes_load_cell_settings_and_cleans_up(self):
        self.assertEqual(self.bus.registers[1] & 0x3F, (5 << 3) | 7)
        self.assertEqual(self.bus.registers[2] & 0xF0, 0x30)
        self.assertTrue(self.bus.registers[0] & 0x80)
        self.sensor.cleanup()
        self.assertTrue(self.bus.closed)

    def test_reads_signed_24_bit_values(self):
        self.bus.readings = [[0x7F, 0xFF, 0xFF], [0x80, 0, 0], [0xFF, 0xFF, 0xFF]]
        self.assertEqual(self.sensor.read_raw(), 8388607)
        self.assertEqual(self.sensor.read_raw(), -8388608)
        self.assertEqual(self.sensor.read_raw(), -1)

    def test_timeout_and_incomplete_read_are_errors(self):
        self.bus.data_ready = False
        self.module.time.sleep_intervals.clear()
        with self.assertRaisesRegex(TimeoutError, "reading timed out"):
            self.sensor.read_raw(timeout=0.005)
        self.assertEqual(self.module.time.sleep_intervals, [1.0])
        self.bus.data_ready = True
        self.bus.readings = [[0, 0]]
        with self.assertRaisesRegex(OSError, "incomplete"):
            self.sensor.read_raw()

    def test_tare_calibrate_and_read_weight_with_negative_slope(self):
        self.bus.readings = [[0, 3, 0xE8], [0, 3, 0x20], [0, 3, 0x84]]
        self.assertEqual(self.sensor.tare(samples=1), 1000)
        self.assertEqual(self.sensor.calibrate(100, samples=1), -2)
        self.assertEqual(self.sensor.read_weight(samples=1), 50)

    def test_requires_calibration_and_rejects_invalid_values(self):
        with self.assertRaises(RuntimeError):
            self.sensor.read_weight()
        with self.assertRaises(RuntimeError):
            self.sensor.calibrate(100)
        with self.assertRaises(ValueError):
            self.sensor.tare(samples=0)
        self.sensor.tare(samples=1)
        with self.assertRaises(ValueError):
            self.sensor.calibrate(float("nan"))
        with self.assertRaisesRegex(ValueError, "matches"):
            self.sensor.calibrate(100, samples=1)

    def test_initialization_failure_closes_bus(self):
        self.bus.power_ready = False
        with self.assertRaisesRegex(TimeoutError, "power-up timed out"):
            self.module.NAU7802()
        self.assertTrue(self.bus.closed)

    def test_internal_calibration_failure_closes_bus(self):
        self.bus.calibration_error = True
        with self.assertRaisesRegex(RuntimeError, "internal calibration failed"):
            self.module.NAU7802()
        self.assertTrue(self.bus.closed)


if __name__ == "__main__":
    unittest.main()
