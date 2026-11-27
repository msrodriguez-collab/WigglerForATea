from components.pca9685 import PCA9685Board
from components.pca9685_servo import PCA9685Servo
from components.recordingsound import I2SMicrophoneRecorder, SpeechToTextConverter
from components.leddriver import colorduty
from components.stepper import A4988_Double_Stepper
from components.mcp9808_mod import mcp9808
from components.HCSR04_mod import HCSR04
from components.nau7802_mod import NAU7802
from components.cashier import Cashier
import time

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
#   Pi 5V -> A4988 VDD and logic power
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
#   Channel 8 -> Stirring Motor
# Board 2 (Servos)
#   Channel 0 -> Stirring Servo
#   Channel 1 -> Arm Pivot
#   Channel 2 -> Arm Elbow
#   Channel 3 -> Arm Claw

#GPIO Pins
TURNTABLE = 5
AUGER = 6
DIR = 13
ENABLE = 26
#microstepping
MICROSTEPS = 16
#PCA9685 Channels for LEDs and Motors
RED1 = 0
GREEN1 = 1
BLUE1 = 2
GREEN2 = 3
RED2 = 4
BLUE2 = 5
MILK_PUMP = 6
MATCHA_PUMP = 7
TARO_PUMP = 8
STIRRING_MOTOR = 9
#hexcodes for LEDs
colorpurp = 0x8E0AF2
colorgreen = 0x76A635
colorwhite = 0xFFFFFF
colorred = 0xFF0000
coloryellow = 0xFFD900

stepper = A4988_Double_Stepper(DIR, TURNTABLE, AUGER, ENABLE)
ultrasonic_sensor = HCSR04()
led_motorboard = PCA9685Board(frequency=1000)
servoboard = PCA9685Board(address=0x41)
stirringservo = PCA9685Servo(servoboard, channel=0)
armpivot = PCA9685Servo(servoboard, channel=1)
armelbow = PCA9685Servo(servoboard, channel=2)
armclaw = PCA9685Servo(servoboard, channel=3)
tempsensor = mcp9808()
loadcell = NAU7802()
cashier = Cashier()

#note: these should be adjusted based on where we need the servos to start
stirringservo.set_angle(0)
armpivot.set_angle(0)
armelbow.set_angle(0)
armclaw.set_angle(0)
time.sleep(0.5)  # Give some time for the servos to reach their initial positions
#Identify when customer is close (40 cm)
customerclose = False
while customerclose == False:
    distance = ultrasonic_sensor.echo()
    if distance <= 0.4:
        customerclose = True
    time.sleep(0.1)

cashier.speak("Cashier: Hello! Welcome to the boba stand.")
flavor = cashier.flavor()
boba_amount = cashier.boba_amount()
cashier.speak(f"You ordered {flavor} tea with {boba_amount} boba.")
cashier.speak("Please wait while we prepare your order.")

# Prepare the boba order based on flavor and amount
#setting flavor LED based on the chosen flavor
if flavor == "taro":
    red, green, blue = colorduty(colorpurp)
elif flavor == "matcha":
    red, green, blue = colorduty(colorgreen)
elif flavor == "milk":
    red, green, blue = colorduty(colorwhite)

led_motorboard.set_pwm(RED1, red*65535/100)
led_motorboard.set_pwm(GREEN1, green*65535/100)
led_motorboard.set_pwm(BLUE1, blue*65535/100)

#setting second LED to red to indicate progress
led_motorboard.set_pwm(RED2, 65535)
led_motorboard.set_pwm(GREEN2, 0)
led_motorboard.set_pwm(BLUE2, 0)

#turning turntable 90 degrees to boba auger
for _ in range(800):
    stepper.step1()
    time.sleep(0.001)
#determining number of auger turns based on boba amount
if boba_amount == "none":
    auger_turns = 0
elif boba_amount == "small":
    auger_turns = 3200
elif boba_amount == "medium":
    auger_turns = 6400
elif boba_amount == "large":
    auger_turns = 9600

#turning auger based on determined number of turns
for _ in range(auger_turns):
    stepper.step2()
    time.sleep(0.001)

#turning tunrtable 90 degrees to the next position
for _ in range(800):
    stepper.step1()
    time.sleep(0.001)

#dispensing drink
if flavor == "taro":
    led_motorboard.set_pwm(TARO_PUMP, 65535)
    time.sleep(10)
elif flavor == "matcha":
    led_motorboard.set_pwm(MATCHA_PUMP, 65535)
    time.sleep(10)
elif flavor == "milk":
    led_motorboard.set_pwm(MILK_PUMP, 65535)
    time.sleep(10)

#Note: using a simple timer for now. We will need to change this to instead detect weight from the load cell.
#turning off all pumps after dispensing
led_motorboard.set_pwm(TARO_PUMP, 0)
led_motorboard.set_pwm(MATCHA_PUMP, 0)
led_motorboard.set_pwm(MILK_PUMP, 0)

#turning indicator LED yellow 
red, green, blue = colorduty(coloryellow)
led_motorboard.set_pwm(RED2, red*65535/100)
led_motorboard.set_pwm(GREEN2, green*65535/100)
led_motorboard.set_pwm(BLUE2, blue*65535/100)
#turning turntable 90 degrees to the next position
for _ in range(800):
    stepper.step1()
    time.sleep(0.001)
#lowering stirring arm 
stirringservo.set_angle(90)  # Adjust this angle as needed to lower the arm
time.sleep(0.5)  # Give some time for the servo to reach the lowered position
#stirring the drink
led_motorboard.set_duty_cycle(STIRRING_MOTOR, 32767)
time.sleep(5)  # Stir for 5 seconds
led_motorboard.set_duty_cycle(STIRRING_MOTOR, 0)  # Stop stirring

#after this, we need to implement code to move the arm as needed
#during this process, we should take a temperature reading and give a warning if needed
#I will leave the specifics up to Michael
