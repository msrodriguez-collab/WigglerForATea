import RPi.GPIO as GPIO
from time import sleep

GPIO.setmode(GPIO.BCM)
GPIO.setup(17, GPIO.OUT)

try:
    GPIO.output(17, GPIO.HIGH)
    sleep(10e-6)
    GPIO.output(17, GPIO.LOW)
finally:
    GPIO.cleanup()
