#!/usr/bin/env python3
"""
MCP9808 temperature sensor driver.

Revised by: Ran Yang, September 2025
Revised 9/26/2026: address check, MCP9808 class name, negative-limit encoding fix
Revised 11/27/2026: Felix added high-resolution temperature reading for the final project
Revised 12/7/2026: Fixed decode() method signature, configured 0.125C resolution, and added cleanup()

read_temperature() intentionally returns whole degrees only (Lab 6 Task 3 adds the fraction).
read_temp_high_res() returns the temperature with 0.125C fractional resolution.


Pin Configuration for Raspberry Pi 4:
- Vdd to GPIO1 (3.3V)
- Gnd to any GPIO ground
- SCL to GPIO3
- SDA to GPIO2
- Alert to a user-defined GPIO pin (can be left floating)
- A0, A1, and A2 define the chip's address. Max 8 chips (0b000 to 0b111) can be used simultaneously.
  Floating all address pins results in address 0b000 = 0x18; A0 tied to 3.3V gives 0x19.
- The LIS3DH accelerometer also uses 0x18. If both are on the bus, tie the LIS3DH SDO
  pin to 3.3V (the LIS3DH moves to 0x19).
"""

import smbus2


class mcp9808:
    DEFAULT_ADDRESS = 0x18
    REG_CONFIG = 0x01
    REG_TCRITICAL = 0x04
    REG_TEMPERATURE = 0x05
    REG_MANUFACTURER_ID = 0x06
    REG_RESOLUTION = 0x08

    def __init__(self, i2c_addr=DEFAULT_ADDRESS, resolution=0.125):
        self.i2c_addr = i2c_addr
        self.bus = smbus2.SMBus(1)

        try:
            # Manufacturer ID register 0x06 must read 0x0054, otherwise another chip answers here
            try:
                manufacturer_id = self._swap_bytes(
                    self.bus.read_word_data(self.i2c_addr, self.REG_MANUFACTURER_ID)
                )
            except OSError as exc:
                raise RuntimeError(
                    f"No device answered at address 0x{i2c_addr:02X}. "
                    "Run i2cdetect -y 1 and check the wiring."
                ) from exc

            if manufacturer_id != 0x0054:
                raise RuntimeError(
                    f"The device at address 0x{i2c_addr:02X} is not an MCP9808. "
                    "Is the LIS3DH also at 0x18? Tie its SDO pin to 3.3V so it moves to 0x19."
                )

            # Configure hardware ADC resolution (defaults to 0.125C -> 130 ms conversion time)
            self.set_resolution(resolution)
        except Exception:
            self.bus.close()
            raise

    def configure(self, config_value=0):
        self._write_word(self.REG_CONFIG, config_value)
        read_config = self._swap_bytes(
            self.bus.read_word_data(self.i2c_addr, self.REG_CONFIG)
        )
        print(f"Temperature sensor configured as: {bin(read_config)}")

    def read_temperature(self):
        """Return ambient temperature in whole degrees Celsius (integer)."""
        raw_word = self.bus.read_word_data(self.i2c_addr, self.REG_TEMPERATURE)
        temp_data = self._swap_bytes(raw_word) & 0x1FFF
        sign = (temp_data & 0x1000) >> 12
        integer_part = (temp_data & 0x0FFF) >> 4
        if sign:
            return integer_part - 256
        return integer_part

    def set_critical_temperature(self, temp_c):
        temp_encoded = self._encode_temperature(temp_c)
        self._write_word(self.REG_TCRITICAL, temp_encoded)

    def set_resolution(self, resolution=0.125):
        """Set ADC resolution: 0.5, 0.25, 0.125 (default), or 0.0625 degrees C."""
        resolution_map = {0.5: 0, 0.25: 1, 0.125: 2, 0.0625: 3}
        if resolution not in resolution_map:
            raise ValueError("resolution must be 0.5, 0.25, 0.125, or 0.0625")
        self.bus.write_byte_data(
            self.i2c_addr, self.REG_RESOLUTION, resolution_map[resolution]
        )

    def _swap_bytes(self, value):
        return ((value & 0xFF) << 8) | ((value & 0xFF00) >> 8)

    def _write_word(self, reg, value):
        """Write a 16-bit word to the specified register."""
        self.bus.write_word_data(self.i2c_addr, reg, self._swap_bytes(value))

    def _encode_temperature(self, temp_c):
        """Encode temperature for writing to limit registers (0.25C steps, bits 12..2)."""
        raw = int(round(temp_c * 16))
        return raw & 0x1FFC

    def decode(self, raw_word):
        """Decode raw SMBus 16-bit word to Celsius at 0.125C resolution."""
        temp_data = self._swap_bytes(raw_word) & 0x1FFF  # Strip alert flag bits (15..13)
        sign = (temp_data & 0x1000) >> 12
        magnitude = temp_data & 0x0FFF
        integer_part = magnitude >> 4
        fractional_part = (magnitude & 0b1110) / 16.0    # Top 3 fractional bits = 0.125C steps
        temp_c = integer_part + fractional_part
        if sign:
            return temp_c - 256.0
        return temp_c

    def read_temp_high_res(self):
        """Return ambient temperature in degrees Celsius with 0.125C resolution."""
        raw_word = self.bus.read_word_data(self.i2c_addr, self.REG_TEMPERATURE)
        return self.decode(raw_word)

    def cleanup(self):
        """Close the SMBus handle cleanly on shutdown."""
        self.bus.close()


# The Lab 6 manual imports the class as MCP9808; both names work.
MCP9808 = mcp9808
