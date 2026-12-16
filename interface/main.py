import time
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from components.pca9685 import PCA9685
from components.a4988_stepper import A4988_Double_Stepper
from components.cup_arm import CupArm
from components.hcsr04 import HCSR04
from components.mcp9808 import mcp9808
from components.nau7802 import NAU7802
from components.right_pocket_pickup_driver import RightPocketPickupDriver
from interface.cashier import Cashier
from components.dwin_lcd import DwinLCD
import RPi.GPIO as GPIO

# -- Pi Pin Configuration --
# Microphone Chip
#   Pi 3v3 -> Microphone 3V
#   Pi GND -> Microphone GND
#   Pi BCM 18 -> Mic BCLK
#   Pi BCM 19 -> Mic LRCL
#   Pi BCM 20 -> Mic DOUT
# Stepper Motors - Shared DIR, microstepping set to 1/16 (physically soldered)
#   Pi BCM 5 -> STEP1
#   Pi BCM 6 -> STEP2
#   Pi BCM 13 -> DIR
#   Pi BCM 26 -> ENABLE
#   Pi 3v3 -> A4988 VDD and logic power
#   Pi 3v3 -> both microstep pins for each A4988 chip
#   Pi GND -> shared A4988 GND
#   Pi GND -> shared A4988 GND
#   Also needs an external power supply of at least 8V
# HC-SR04 Ultrasonic Sensor
#   Pi BCM 23 -> TRIG
#   Pi BCM 24 -> ECHO
#   Pi GND -> GND
#   Pi 5V -> VCC
# -- I2C Devices --
# PCA9685 Boards
#   Pi BCM 2 (SDA) -> SDA
#   Pi BCM 3 (SCL) -> SCL
#   Pi GND -> I2C GND
#   Pi 3v3 -> I2C VCC
#   5V supply -> V+ (needed for LEDs)
#   First PCA9685 board address is 0x40 by default
#   Second PCA9685 board address is 0x41 by default (can be set by soldering the address pins on the board)
# MCP9808 Temperature Sensor
#   Pi BCM 2 (SDA) -> SDA
#   Pi BCM 3 (SCL) -> SCL
#   Pi GND -> I2C GND
#   Pi 3v3 -> I2C VCC
#   Default I2C address is 0x18
# NAU7802 ADC (For the load cell)
#   Pi BCM 2 (SDA) -> SDA
#   Pi BCM 3 (SCL) -> SCL
#   Pi GND -> I2C GND
#   Pi 3v3 -> I2C VCC
#   Default I2C address is 0x2A
# -- PCA9685 Pin Configuration --
# Board 1 (LEDs and DC motors)
#   Channel 0 -> Red LED 1
#   Channel 1 -> Green LED 1
#   Channel 2 -> Blue LED 1
#   Channel 3 -> Green LED 2
#   Channel 4 -> Red LED 2
#   Channel 5 -> Blue LED 2
#   Channel 6 -> Milk Tea Pump
#   Channel 7 -> Matcha Tea Pump
#   Channel 8 -> Taro Tea Pump
#   Channel 9 -> Stirring Motor
# Board 2 (Servos)
#   Channel 0 -> Stirring Servo
#   Channel 1 -> Arm Pivot
#   Channel 2 -> Arm Elbow
#   Channel 3 -> Arm Claw
#-- LCD Display (if used) --
#   Uses UART - make sure this is enabled!
#   PI BCM 14 (TX) -> LCD RX
#   PI BCM 15 (RX) -> LCD TX
#   Pi GND -> LCD GND
#   Pi 5V -> LCD VCC


#GPIO Pins
TURNTABLE = 0
AUGER     = 6
DIR       = 13
ENABLE    = 26

#PCA9685 Channels for LEDs and Motors
FLAVOR_LED_CHANNELS = (0, 1, 2)
INDICATOR_LED_CHANNELS = (3, 4, 5)

MILK_PUMP   = 6
MATCHA_PUMP = 7
TARO_PUMP   = 8
STIRRING_MOTOR = 9

#Ultrasonic Sensor
ULT_TRIG = 23
ULT_ECHO = 24

#hexcodes for LEDs
colors = {
    "taro": 0x8E0AF2,
    "matcha": 0x76A635,
    "milk": 0xFFFFFF,
    "wiggler": 0xFFD900,

    "red": 0xFF0000,
    "yellow": 0xFFD900
}

boba_amount_converter = {
    "none"  : 0,
    "small" : 360,
    "medium": 720,
    "large" : 1080,
}
STEPPER_SPEED_DEGREES_PER_SECOND = 112.5


#steppers
steppers = A4988_Double_Stepper(DIR, TURNTABLE, AUGER, ENABLE)
turntable = steppers.motor1()
auger     = steppers.motor2()

#motors and leds
led_motor_board = PCA9685(address=0x41, frequency=1000)
flavor_led     = led_motor_board.put_led(*FLAVOR_LED_CHANNELS)
indicator_led  = led_motor_board.put_led(*INDICATOR_LED_CHANNELS)
milk_pump      = led_motor_board.put_motor(MILK_PUMP)
matcha_pump    = led_motor_board.put_motor(MATCHA_PUMP)
taro_pump      = led_motor_board.put_motor(TARO_PUMP)
stirring_motor = led_motor_board.put_motor(STIRRING_MOTOR)

pumps_by_flavor = {
    "taro": taro_pump,
    "matcha": matcha_pump,
    "milk": milk_pump,
}

#servos
servoboard = PCA9685(address=0x40)
stirring_servo = servoboard.add_servo(
    channel=0, config_name="stirring_servo"
)


cup_arm = CupArm(servoboard)
pickup_driver = RightPocketPickupDriver(cup_arm)

#sensors
ultrasonic_sensor = HCSR04(TRIG=ULT_TRIG, ECHO=ULT_ECHO)

tempsensor = mcp9808()
scale      = NAU7802()

#lcd
lcd = DwinLCD(port="/dev/ttyAMA0", timeout=1.0)
lcd.connect()

# Initialize Cashier (loads config.json scale settings and zeros the platform)
cashier = Cashier(scale=scale, pumps=pumps_by_flavor)
try:

    #@TODO: these should be adjusted based on where we need the servos to start
    stirring_servo.set_angle(120)
    cup_arm.set_joint_angles(0, 0)
    cup_arm.set_gripper_angle(0)
    time.sleep(0.5)  # Give some time for the servos to reach their initial positions


    # Wait until a customer is within 40 cm.
    ultrasonic_sensor.wait_for_presence(max_distance=0.4)

    lcd.show_welcome()
    cashier.speak("Hello! Welcome to Wiggler To a Tea.")
    lcd.show_flavor_menu()
    flavor = cashier.get_flavor()
    lcd.show_boba_menu()
    boba_amount = cashier.boba_amount()
    lcd.show_order_summary(flavor, boba_amount)
    cashier.speak(f"You ordered {flavor} tea with {boba_amount} boba.")
    cashier.speak("Please wait while we prepare your order.")

    # Prepare the boba order based on flavor and amount

    #Setting indicator leds
    flavor_led.set_color(colors[flavor])
    indicator_led.set_color(colors["red"])

    #Turning turntable
    turntable.turn(-90, STEPPER_SPEED_DEGREES_PER_SECOND)

    lcd.show_preparing(step = "Dispensing Boba...", progress=25)
    #turning auger based on boba amount
    auger_turns = boba_amount_converter[boba_amount]
    auger.turn(auger_turns, STEPPER_SPEED_DEGREES_PER_SECOND)

    #turning tunrtable 90 degrees to the next position
    turntable.turn(-90, STEPPER_SPEED_DEGREES_PER_SECOND)

    lcd.show_preparing(step = "Pouring Tea...", progress=50)
    #dispensing drink via Cashier
    cashier.pour_tea(flavor)

    #turning indicator LED yellow 
    indicator_led.set_color(colors["yellow"])

    #turning turntable 90 degrees to the next position
    turntable.turn(-90, STEPPER_SPEED_DEGREES_PER_SECOND)
    lcd.show_preparing(step = "Stirring...", progress=75)
    #lowering stirring arm 
    stirring_servo.set_angle(0)  # Adjust this angle as needed to lower the arm
    time.sleep(0.5)  # Give some time for the servo to reach the lowered position
    #stirring the drink
    stirring_motor.set_speed(50)
    time.sleep(5)  # Stir for 5 seconds
    stirring_motor.set_speed(0)  # Stop stirring

    stirring_servo.set_angle(120)  # Raise the stirring arm back up
    time.sleep(0.5)  # Give some time for the servo to reach the

    turntable.turn(-90, STEPPER_SPEED_DEGREES_PER_SECOND)

    lcd.show_preparing(step = "Moving to Pickup Area...", progress=100)
    pickup_driver.run()
    temp = tempsensor.read_temperature()
    if temp > 30:
        cashier.speak(f"Warning: The temperature is {temp:.1f}°C, which is above the safe limit. Please be cautious when picking up your drink.")
    else: 
        cashier.speak(f"The temperature is {temp:.1f}°C. Your drink is ready for pickup. Enjoy!")
finally:
    # Ensure all DC motors/pumps are stopped on exit or error
    taro_pump.set_speed(0)
    matcha_pump.set_speed(0)
    milk_pump.set_speed(0)
    stirring_motor.set_speed(0)

    # Reset all servos to their initial positions
    stirring_servo.set_angle(120)
    cup_arm.set_joint_angles(0, 0)
    cup_arm.set_gripper_angle(0)
    cup_arm.cleanup()
    #cleanup 
    scale.cleanup()
    ultrasonic_sensor.cleanup()
    led_motor_board.cleanup()
    servoboard.cleanup()
