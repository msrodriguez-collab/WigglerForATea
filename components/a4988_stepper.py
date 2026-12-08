"""
Driver for the project's dual-A4988 stepper board.
7 pins needed
- V_motor (~8-24)
- V_logic (3.3)
- Gnd
- Dir (shared)
- Step 1
- Step 2
- En (shared, active-low)
"""

import math
import time

import RPi.GPIO as GPIO


MICROSTEPS = 16
FULL_STEPS_PER_REVOLUTION = 200
STEPS_PER_REVOLUTION = MICROSTEPS * FULL_STEPS_PER_REVOLUTION
DEGREES_PER_STEP = 360 / STEPS_PER_REVOLUTION


class A4988Motor:
    def __init__(self, driver, step_pin):
        self._driver = driver
        self._step_pin = step_pin
        self._position_steps = 0

    def step(self):
        self._driver._pulse(self._step_pin)
        self._position_steps += 1 if self._driver._direction == 0 else -1

    def turn(self, degrees, speed):
        """Move by degrees at speed in degrees per second."""
        if not math.isfinite(degrees):
            raise ValueError("degrees must be finite")
        if not math.isfinite(speed) or speed <= 0:
            raise ValueError("speed must be finite and positive")

        steps = round(abs(degrees) * STEPS_PER_REVOLUTION / 360)
        if steps == 0:
            return

        self._driver._set_direction(0 if degrees > 0 else 1)
        step_delay = 360 / (STEPS_PER_REVOLUTION * speed)

        self._driver.on()                                       # <<< ADDED: Enable only during move
        try:
            time.sleep(1e-4)                                    # <<< ADDED: Settle DIR & EN
            for _ in range(steps):
                self.step()
                time.sleep(step_delay)
        finally:
            GPIO.output(self._step_pin, 0)                      # <<< ADDED: Clamp STEP pin low
            self._driver.off()                                  # <<< ADDED: Disable outputs when done

    def get_position(self):
        return self._position_steps * DEGREES_PER_STEP

    def reset_position(self):
        self._position_steps = 0


class A4988_Double_Stepper:
    """Control two A4988 step outputs with a shared direction and enable pin."""

    def __init__(self, DIR, STEP1, STEP2, EN):
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(EN, GPIO.OUT, initial=GPIO.HIGH)             # <<< CHANGED: Start DISABLED (EN=1)
        GPIO.setup(DIR, GPIO.OUT, initial=GPIO.LOW)             # <<< CHANGED: Clamp low on init
        GPIO.setup(STEP1, GPIO.OUT, initial=GPIO.LOW)           # <<< CHANGED: Clamp low on init
        GPIO.setup(STEP2, GPIO.OUT, initial=GPIO.LOW)           # <<< CHANGED: Clamp low on init

        self.DIR = DIR
        self.STEP1 = STEP1                                      # <<< ADDED
        self.STEP2 = STEP2                                      # <<< ADDED
        self.EN = EN

        self._direction = 0
        self._motor1 = A4988Motor(self, STEP1)
        self._motor2 = A4988Motor(self, STEP2)

    def motor1(self):
        return self._motor1

    def motor2(self):
        return self._motor2

    def _pulse(self, pin):
        GPIO.output(pin, 1)
        time.sleep(1e-6)
        GPIO.output(pin, 0)

    def _set_direction(self, val):
        if val not in (0, 1):
            raise ValueError("direction must be 0 or 1")
        self._direction = val
        GPIO.output(self.DIR, val)

    def off(self):
        """Disable A4988 FET outputs (EN is active-low) and clamp STEP pins low."""
        GPIO.output(self.EN, 1)
        GPIO.output(self.STEP1, 0)                              # <<< ADDED
        GPIO.output(self.STEP2, 0)                              # <<< ADDED

    def on(self):
        """Enable A4988 FET outputs (EN is active-low)."""
        GPIO.output(self.EN, 0)

    def cleanup(self):
        self.off()                                              # <<< ADDED
        GPIO.cleanup((self.DIR, self.STEP1, self.STEP2, self.EN))


def test_double():
    myserv = A4988_Double_Stepper(13, 0, 6, 26)
    try:
        motor1 = myserv.motor1()
        motor2 = myserv.motor2()
        print("step 1")
        motor1.turn(360, 100)
        print("step 1")
        motor2.turn(180, 100)

        motor1.turn(-90, 45)
        print(f"Motor 1 position: {motor1.get_position()} degrees")
        print(f"Motor 2 position: {motor2.get_position()} degrees")
    finally:
        myserv.cleanup()


if __name__ == "__main__":
    test_double()
