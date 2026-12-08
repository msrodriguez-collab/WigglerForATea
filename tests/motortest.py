from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.pca9685 import PCA9685
from components.a4988_stepper import A4988_Double_Stepper
import time

steppers = A4988_Double_Stepper(13, 0, 6, 26)
motorboard = PCA9685(address=0x41, frequency=100)
motor1 = motorboard.put_motor(6)
motor2 = motorboard.put_motor(7)
motor3 = motorboard.put_motor(8)
motor4 = motorboard.put_motor(9)

try:
    while True:
        motor1.set_speed(50)
        print(2)
        time.sleep(3)
        motor1.set_speed(0)
        motor2.set_speed(50)
        print(2)
        time.sleep(3)
        motor2.set_speed(0)
        motor3.set_speed(50)
        print(3)
        time.sleep(3)
        motor3.set_speed(0)
        motor4.set_speed(50)
        print(4)
        time.sleep(3)
        motor4.set_speed(0)
finally:
    motorboard.cleanup()