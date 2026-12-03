"""HC-SR04 ultrasonic distance sensor driver."""

import math
import time

import RPi.GPIO as GPIO


class HCSR04:
    TIMEOUT = 0.040
    MAXECHO = 0.025
    def __init__(self, TRIG=23, ECHO=24):
        self.trig_pin = TRIG
        self.echo_pin = ECHO
        self.TIMEOUT = self.TIMEOUT
        self.MAXECHO = self.MAXECHO
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(self.trig_pin, GPIO.OUT, initial=GPIO.LOW)
        GPIO.setup(self.echo_pin, GPIO.IN)

    def echo(self):
        GPIO.output(self.trig_pin, GPIO.HIGH)
        time.sleep(10e-6)
        GPIO.output(self.trig_pin, GPIO.LOW)
        start = time.perf_counter()
        while GPIO.input(self.echo_pin) == 0:
            if time.perf_counter() - start > self.TIMEOUT:
                raise TimeoutError("HC-SR04 ECHO did not go high")
        pulse_start = time.perf_counter()
        while GPIO.input(self.echo_pin) == 1:
            if time.perf_counter() - pulse_start > self.MAXECHO:
                raise TimeoutError("HC-SR04 ECHO did not go low")
        pulse_end = time.perf_counter()
        pulsetime = pulse_end - pulse_start
        if pulsetime > self.MAXECHO:
            raise TimeoutError("HC-SR04 ECHO pulse exceeded maximum duration")
        distance = pulsetime * 343 / 2
        return round(distance, 2)

    def wait_for_presence(self, max_distance=0.4, poll_interval=0.1):
        """Wait until an object is within max_distance meters and return distance."""
        for value, name in (
            (max_distance, "max_distance"),
            (poll_interval, "poll_interval"),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be a number")
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")

        while True:
            distance = self.echo()
            if distance <= max_distance:
                return distance
            time.sleep(poll_interval)
    def cleanup(self):
        GPIO.cleanup()

hcsr04 = HCSR04