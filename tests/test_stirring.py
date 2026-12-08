from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.pca9685 import PCA9685
import time

motorboard = PCA9685(address=0x41, frequency=1000)
stirrer = motorboard.put_motor(9)
servoboard = PCA9685(address=0x40, frequency=50)
stirringservo = servoboard.add_servo(0, max_angle=200)

try:
    stirringservo.set_angle(0)
    time.sleep(1)
    #stirrer.set_speed(100)
    time.sleep(1)
finally:
    #stirrer.set_speed(100)
    stirringservo.set_angle(180)
    motorboard.cleanup()
    