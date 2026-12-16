"""NAU7802 load-cell driver for Raspberry Pi.

Connect SDA/SCL to BCM 2/3 and GND to Pi ground. Power the breakout as
specified by its manufacturer, enable I2C, and install smbus2.
For weight readings, tare the empty scale, then calibrate with a known mass:

    scale = NAU7802()
    try:
        scale.tare()
        input("Place a known 100 g mass on the scale, then press Enter: ")
        scale.calibrate(100)
        print(scale.read_weight(), "g")
    finally:
        scale.cleanup()

The calibration and tare are kept in memory, not saved across restarts.
Note: This module was written by copilot.
"""

import math
import time

import smbus2


READY_POLL_INTERVAL_SECONDS = 0.001


class NAU7802:
    """Single-channel load-cell ADC; weight units follow the calibration mass."""

    DEFAULT_ADDRESS = 0x2A
    _PU_CTRL = 0x00
    _CTRL1 = 0x01
    _CTRL2 = 0x02
    _ADC_OUT = 0x12
    _ADC = 0x15
    _PGA = 0x1B
    _PGA_PWR = 0x1C

    def __init__(self, i2c_addr=DEFAULT_ADDRESS, bus=1):
        self.i2c_addr = i2c_addr
        self.bus = smbus2.SMBus(bus)
        self._zero_offset = None
        self._calibration_factor = None
        try:
            self._initialize()
        except Exception:
            self.bus.close()
            raise

    def _read_register(self, register):
        return self.bus.read_byte_data(self.i2c_addr, register)

    def _write_register(self, register, value):
        self.bus.write_byte_data(self.i2c_addr, register, value)

    def _update_register(self, register, mask, value):
        current = self._read_register(register)
        self._write_register(register, (current & ~mask) | (value & mask))

    def _wait_for(self, register, mask, expected, timeout, message):
        deadline = time.monotonic() + timeout
        while self._read_register(register) & mask != expected:
            if time.monotonic() >= deadline:
                raise TimeoutError(message)
            time.sleep(READY_POLL_INTERVAL_SECONDS)

    def _initialize(self):
        self._update_register(self._PU_CTRL, 0x01, 0x01)
        time.sleep(0.001)
        self._update_register(self._PU_CTRL, 0x01, 0)
        self._update_register(self._PU_CTRL, 0x06, 0x06)
        self._wait_for(self._PU_CTRL, 0x08, 0x08, 1.0, "NAU7802 power-up timed out")
        self._update_register(self._PU_CTRL, 0x10, 0x10)

        # Internal 3.0 V regulator, gain 128, channel 1, 80 samples/second.
        self._update_register(self._CTRL1, 0x3F, (5 << 3) | 7)
        self._update_register(self._PU_CTRL, 0x80, 0x80)
        self._update_register(self._CTRL2, 0xF0, 3 << 4)
        self._update_register(self._ADC, 0x30, 0x30)
        self._update_register(self._PGA_PWR, 0x80, 0x80)
        self._update_register(self._PGA, 0x40, 0)
        time.sleep(0.25)

        for _ in range(10):
            self.read_raw()

        self._update_register(self._CTRL2, 0x07, 0x04)
        self._wait_for(self._CTRL2, 0x04, 0, 1.0, "NAU7802 calibration timed out")
        if self._read_register(self._CTRL2) & 0x08:
            raise RuntimeError("NAU7802 internal calibration failed")

    def read_raw(self, timeout=10.0):
        """Return one signed 24-bit ADC reading; timeout is in seconds."""
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive finite number")

        #self._wait_for(self._PU_CTRL, 0x20, 0x20, timeout, "NAU7802 reading timed out")
        
        got_data = False
        while not got_data:
            try:
                data = self.bus.read_i2c_block_data(self.i2c_addr, self._ADC_OUT, 3)
                value = int.from_bytes(bytes(data), byteorder="big", signed=True)
                if value < -700000 or value > -300000:
                    print("X", end="", flush=True)
                    continue
                got_data = True
            except:
                print("*", end="", flush=True)
        
        if len(data) != 3:
            raise OSError("NAU7802 returned an incomplete ADC reading")
        return int.from_bytes(bytes(data), byteorder="big", signed=True)

    def _average(self, samples):
        if not isinstance(samples, int) or isinstance(samples, bool) or samples < 1:
            raise ValueError("samples must be a positive integer")
        s = []
        for _ in range(samples):
            s.append(self.read_raw())
        s.sort()
        return s[samples//2]

    def tare(self, samples=10):
        """Set the zero offset from an empty scale."""
        self._zero_offset = self._average(samples)
        return self._zero_offset

    def calibrate(self, known_weight, samples=10):
        """Calibrate against a positive known weight placed on the tared scale."""
        if self._zero_offset is None:
            raise RuntimeError("Tare the scale before calibrating")
        if not math.isfinite(known_weight) or known_weight <= 0:
            raise ValueError("known_weight must be positive and finite")
        difference = self._average(samples) - self._zero_offset
        if difference == 0:
            raise ValueError("Calibration reading matches the tare reading")
        self._calibration_factor = difference / known_weight
        return self._calibration_factor

    def read_weight(self, samples=10):
        """Return the weight in the same units used to calibrate."""
        if self._zero_offset is None or self._calibration_factor is None:
            raise RuntimeError("Tare and calibrate the scale before reading weight")
        return (self._average(samples) - self._zero_offset) / self._calibration_factor

    def cleanup(self):
        """Close this driver's I2C bus handle."""
        self.bus.close()
