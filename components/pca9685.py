import math

import board
import busio
from adafruit_pca9685 import PCA9685 as AdafruitPCA9685
from components.project_config import load_servo_config


class PCA9685:
    def __init__(self, address=0x40, frequency=50):
        self.i2c = busio.I2C(board.SCL, board.SDA)
        self.device = AdafruitPCA9685(self.i2c, address=address)
        self.frequency = frequency
        self.device.frequency = frequency

    def put_led(self, red_channel, green_channel, blue_channel):
        return PCA9685RGBLED(self, red_channel, green_channel, blue_channel)

    def put_motor(self, channel):
        return PCA9685DCMotor(self, channel)

    def set_duty_cycle(self, channel, duty_cycle):
        if not 0 <= channel < 16:
            raise ValueError("PCA9685 channel must be between 0 and 15")
        if not 0 <= duty_cycle <= 0xFFFF:
            raise ValueError("Duty cycle must be between 0 and 65535")

        self.device.channels[channel].duty_cycle = int(duty_cycle)

    def read_duty_cycle(self, channel):
        if not 0 <= channel < 16:
            raise ValueError("PCA9685 channel must be between 0 and 15")
        return self.device.channels[channel].duty_cycle

    def add_servo(self, channel, config_name=None, **kwargs):
        """Create a servo, optionally loading settings from a named JSON profile."""
        if self.frequency != 50:
            raise ValueError("Servos require a PCA9685 frequency of 50 Hz")
        if config_name is not None:
            servo_config = load_servo_config(config_name)
            servo_config.update(kwargs)
            kwargs = servo_config
        return PCA9685Servo(self, channel, **kwargs)
    
    def cleanup(self):
        for channel in self.device.channels:
            channel.duty_cycle = 0
        self.device.deinit()
        self.i2c.deinit()


class PCA9685RGBLED:
    """Control an RGB LED by setting its red, green, and blue PWM channels."""

    def __init__(self, pca, red_channel, green_channel, blue_channel):
        channels = (red_channel, green_channel, blue_channel)
        if any(not 0 <= channel < 16 for channel in channels):
            raise ValueError("PCA9685 channel must be between 0 and 15")
        if len(set(channels)) != len(channels):
            raise ValueError("RGB LED channels must be distinct")

        self.pca = pca
        self.red_channel = red_channel
        self.green_channel = green_channel
        self.blue_channel = blue_channel

    def set_color(self, hex_color):
        if not isinstance(hex_color, int) or isinstance(hex_color, bool):
            raise TypeError("hex_color must be an integer in 0xRRGGBB format")
        if not 0 <= hex_color <= 0xFFFFFF:
            raise ValueError("hex_color must be between 0x000000 and 0xFFFFFF")

        red = (hex_color >> 16) & 0xFF
        green = (hex_color >> 8) & 0xFF
        blue = hex_color & 0xFF

        for channel, component in zip(
            (self.red_channel, self.green_channel, self.blue_channel),
            (red, green, blue),
        ):
            duty_cycle = round((component / 255) ** 2.8 * 0xFFFF)
            self.pca.set_duty_cycle(channel, duty_cycle)


class PCA9685DCMotor:
    """Set PWM for an external DC motor driver; do not connect a motor directly."""

    def __init__(self, pca, channel):
        if not 0 <= channel < 16:
            raise ValueError("PCA9685 channel must be between 0 and 15")

        self.pca = pca
        self.channel = channel

    def set_speed(self, duty_cycle_percent):
        if not 0 <= duty_cycle_percent <= 100:
            raise ValueError("duty_cycle_percent must be between 0 and 100")

        duty_cycle = round(duty_cycle_percent * 0xFFFF / 100)
        self.pca.set_duty_cycle(self.channel, duty_cycle)

    def set_duty_cycle(self, duty_cycle):
        self.pca.set_duty_cycle(self.channel, duty_cycle)


class PCA9685Servo:
    def __init__(
        self,
        pca: PCA9685,
        channel,
        min_angle=0,
        max_angle=180,
        min_pulse_us=500,
        max_pulse_us=2500,
        clamp_angle=True,
    ):
        if min_angle >= max_angle:
            raise ValueError("min_angle must be less than max_angle")
        if min_pulse_us <= 0 or min_pulse_us >= max_pulse_us:
            raise ValueError("Pulse widths must be positive and increasing")

        self.pca = pca
        self.channel = channel
        self.min_angle = min_angle
        self.max_angle = max_angle
        self.min_pulse_us = min_pulse_us
        self.max_pulse_us = max_pulse_us
        self.clamp_angle = clamp_angle
        self.angle = None

    def set_pos(self, angle):
        if not math.isfinite(angle):
            raise ValueError("angle must be finite")
        if self.clamp_angle:
            angle = max(self.min_angle, min(self.max_angle, angle))
        angle_fraction = (angle - self.min_angle) / (self.max_angle - self.min_angle)
        pulse_us = self.min_pulse_us + angle_fraction * (
            self.max_pulse_us - self.min_pulse_us
        )
        period_us = 1_000_000 / self.pca.frequency
        duty_cycle = round(pulse_us * 0xFFFF / period_us)
        if not 0 <= duty_cycle <= 0xFFFF:
            raise ValueError("angle produces a duty cycle outside PCA9685 limits")

        self.pca.set_duty_cycle(self.channel, duty_cycle)
        self.angle = angle

    def set_angle(self, angle):
        self.set_pos(angle)

    def stop(self):
        self.pca.set_duty_cycle(self.channel, 0)

    def cleanup(self):
        self.stop()
