from pathlib import Path
import signal
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.pca9685 import PCA9685
from components.a4988_stepper import A4988_Double_Stepper
from components.hcsr04 import HCSR04
from components.mcp9808 import mcp9808
from components.nau7802 import NAU7802
from interface.cashier import Cashier
from components.dwin_lcd import DwinLCD
import time


def _handle_sigterm(_signum, _frame):
    raise KeyboardInterrupt("Received SIGTERM")


signal.signal(signal.SIGTERM, _handle_sigterm)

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
#   Pi 3v3 -> all 3 microstep pins (MS1, MS2, MS3) per A4988
#   Pi GND -> shared A4988 GND
#   Also needs an external power supply of at least 8V
# HC-SR04 Ultrasonic Sensor
#   Pi BCM 17 -> TRIG
#   Pi BCM 27 -> ECHO (via 5V-to-3.3V voltage divider)
#   Pi GND -> GND
#   Pi 5V -> VCC
# -- I2C Devices --
# PCA9685 Boards
#   Pi BCM 2 (SDA) -> SDA
#   Pi BCM 3 (SCL) -> SCL
#   Pi GND -> I2C GND
#   Pi 3v3 -> I2C VCC
#   5V supply -> V+ (needed for LEDs / Servos)
#   Servos PCA9685 board address is 0x40 (50 Hz)
#   LEDs/Motors PCA9685 board address is 0x41 (1000 Hz)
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
# Board 1 (0x41 - LEDs and DC motors)
#   Channel 0 -> Red LED 1
#   Channel 1 -> Green LED 1
#   Channel 2 -> Blue LED 1
#   Channel 3 -> Red LED 2
#   Channel 4 -> Green LED 2
#   Channel 5 -> Blue LED 2
#   Channel 6 -> Milk Tea Pump
#   Channel 7 -> Matcha Tea Pump
#   Channel 8 -> Taro Tea Pump
#   Channel 9 -> Stirring Motor
# Board 2 (0x40 - Servos)
#   Channel 0 -> Stirring Servo
#   Channel 1 -> Arm Pivot
#   Channel 2 -> Arm Elbow
#   Channel 3 -> Arm Claw
# -- LCD Display (if used) --
#   Uses UART - make sure this is enabled!
#   PI BCM 14 (TX) -> LCD RX
#   PI BCM 15 (RX) -> LCD TX
#   Pi GND -> LCD GND
#   Pi 5V -> LCD VCC


# GPIO Pins
TURNTABLE = 0
AUGER     = 6
DIR       = 13
ENABLE    = 26

# PCA9685 Channels for LEDs and Motors
FLAVOR_LED_CHANNELS = (0, 1, 2)
INDICATOR_LED_CHANNELS = (3, 4, 5)

MILK_PUMP      = 6
MATCHA_PUMP    = 7
TARO_PUMP      = 8
STIRRING_MOTOR = 9

# Hexcodes for LEDs
colors = {
    "taro": 0x8E0AF2,
    "matcha": 0x76A635,
    "milk": 0xFFFFFF,

    "red": 0xFF0000,
    "yellow": 0xFFD900,
    "green": 0x00FF00,
    "blue": 0x0000FF,
    "off": 0x000000,
}

boba_amount_converter = {
    "none"  : 0,
    "small" : 360,
    "medium": 720,
    "large" : 1080,
}
STEPPER_SPEED_DEGREES_PER_SECOND = 112.5
TURNTABLE_STEP_DEG = 90  # <<< Reverses turntable direction without affecting auger
HOT_TEMP_WARNING_C = 45.0

# Steppers
steppers = A4988_Double_Stepper(DIR, TURNTABLE, AUGER, ENABLE)
steppers.off()  # Start with A4988 outputs disabled to block DC pump EMI
turntable = steppers.motor1()
auger     = steppers.motor2()


def move_stepper(motor, degrees):
    """Enable A4988 drivers only while moving to block DC pump EMI noise."""
    if degrees == 0:
        return
    steppers.on()
    try:
        motor.turn(degrees, STEPPER_SPEED_DEGREES_PER_SECOND)
    finally:
        steppers.off()


# Motors and LEDs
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

# Servos
servoboard = PCA9685(address=0x40, frequency=50)
stirring_servo = servoboard.add_servo(channel=0, max_angle=200)
armpivot       = servoboard.add_servo(channel=1)
armelbow       = servoboard.add_servo(channel=2)
armclaw        = servoboard.add_servo(channel=3)

# Sensors
ultrasonic_sensor = HCSR04()
tempsensor = mcp9808()  # Uses 0.125C default resolution
scale = NAU7802()

# LCD
lcd = DwinLCD(port="/dev/ttyAMA0", timeout=1.0)
lcd.connect()

# Initialize Cashier (automatically loads scale_config.json and zeros empty platform)
cashier = Cashier(scale=scale, pumps=pumps_by_flavor)           

try:
    # @TODO: adjust initial servo angles based on physical stops
    stirring_servo.set_angle(200)
    armpivot.set_angle(90)
    armelbow.set_angle(90)
    armclaw.set_angle(90)
    time.sleep(0.5)  # Give servos time to reach initial positions

    # Wait until a customer is within 40 cm
    ultrasonic_sensor.wait_for_presence(max_distance=0.4)

    lcd.show_welcome()
    cashier.speak("Hello! Welcome to the boba stand.")
    lcd.show_flavor_menu()
    flavor = cashier.get_flavor()
    lcd.show_boba_menu()
    boba_amount = cashier.boba_amount()
    lcd.show_order_summary(flavor, boba_amount)
    cashier.speak(f"You ordered {flavor} tea with {boba_amount} boba.")
    cashier.speak("Please wait while we prepare your order.")

    # Setting indicator LEDs
    flavor_led.set_color(colors[flavor])
    indicator_led.set_color(colors["red"])

    # Station 1 -> Boba Auger
    lcd.show_preparing(
        step="BOBA",
        detail="Dispensing boba...",
        progress=25,
    )
    move_stepper(turntable, TURNTABLE_STEP_DEG)

    # Turn auger based on boba amount
    auger_turns = boba_amount_converter[boba_amount]
    move_stepper(auger, auger_turns)

    # Station 2 -> Pouring Tea & Scale
    lcd.show_preparing(
        step="POURING",
        detail=f"Pouring {flavor} tea...",
        progress=50,
    )
    move_stepper(turntable, TURNTABLE_STEP_DEG)

    # Dispense drink via Cashier (steppers remain disabled while pump runs)
    cashier.pour_tea(flavor)

    # Turn indicator LED yellow
    indicator_led.set_color(colors["yellow"])

    # Station 3 -> Stirring
    lcd.show_preparing(
        step="STIRRING",
        detail="Mixing your drink...",
        progress=75,
    )
    move_stepper(turntable, TURNTABLE_STEP_DEG)

    # Lower stirring arm and stir
    stirring_servo.set_angle(30)
    time.sleep(1)
    stirring_motor.set_speed(100)
    time.sleep(5)
    stirring_motor.set_speed(0)

    # Raise stirring arm back to its retracted position
    stirring_servo.set_angle(200)
    time.sleep(0.5)

    # Station 4 -> Rotate final 90 degrees to Pickup Area
    lcd.show_preparing(
        step="PICKUP",
        detail="Moving to pickup area...",
        progress=95,
    )
    move_stepper(turntable, TURNTABLE_STEP_DEG)
    time.sleep(0.5)

    # @TODO: Arm handoff sequence (Michael)

    # Read 0.125C high-resolution temperature and warn if hot
    lcd.show_ready()
    temp = tempsensor.read_temperature()
    print(f"Tea Temperature: {temp:.3f} C")
    indicator_led.set_color(colors["green"])
    if temp >= HOT_TEMP_WARNING_C:
        cashier.speak(f"Caution! Your tea is hot at {temp:.1f} degrees Celsius.")
    cashier.speak("Your order is ready!")

except KeyboardInterrupt:
    print("\nShutdown requested; disabling steppers and cleaning up.")

finally:
    # Disable the A4988 drivers before any other cleanup can fail.
    steppers.cleanup()

    # 1. Ensure all DC motors/pumps are stopped immediately
    taro_pump.set_speed(0)
    matcha_pump.set_speed(0)
    milk_pump.set_speed(0)
    stirring_motor.set_speed(0)

    # 2. Reset all servos to their initial positions
    stirring_servo.set_angle(200)
    armpivot.set_angle(90)
    armelbow.set_angle(90)
    armclaw.set_angle(90)
    time.sleep(0.5)

    # 3. Turn off LEDs BEFORE deinitializing led_motor_board
    flavor_led.set_color(colors["off"])
    indicator_led.set_color(colors["off"])

    # 4. Close background Whisper server, UART, I2C buses, and GPIO
    cashier.transcriber.close()
    lcd.close()
    tempsensor.cleanup()
    scale.cleanup()
    led_motor_board.cleanup()
    servoboard.cleanup()
    ultrasonic_sensor.cleanup()
