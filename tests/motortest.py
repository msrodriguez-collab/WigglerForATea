from components.pca9685 import PCA9685
import time

motorboard = PCA9685(address=0x41)
motor1 = motorboard.put_motor(6)
motor2 = motorboard.put_motor(7)
motor3 = motorboard.put_motor(8)

try:
    while True:
        motor1.set_speed(100)
        time.sleep(1)
        motor1.set_speed(0)
        motor2.set_speed(100)
        time.sleep(1)
        motor2.set_speed(0)
        motor3.set_speed(100)
        time.sleep(1)
        motor3.set_speed(0)
finally:
    motorboard.cleanup()