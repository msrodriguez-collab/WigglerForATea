# Parts List
This contains both a parts list and a wiring guide. 

# Power
HUSB238 - USB-C power delivery breakout board. Count: 1
XL4016E1 - Buck Converter for various voltage levels. Count: 1

# Powered Parts
NEMA-17 Stepper - Stepper motor used for turntable and auger control. Count: 2
DC Water Pumps - 3-6V DC water pumps for the tea, not sure what the part name is. We used these: https://www.amazon.com/dp/B09PJZQHWY?ref=ppx_yo2ov_dt_b_fed_asin_title. Count: 3
SG90 micro servo motors - Used for the arm and stirrer. Count: 3
DC motor - Just a standard brushed DC motor, for the stirrer. Count: 1
RGB LED - One for the progress indicator, one for the flavor indicator. Count: 2

# Driver Boards
PCA9685 Breakout - Any breakout board will do. Works over I2C, default address is 0x40. The second can be set to another address by soldering. Count: 2
A4988 - Stepper motor drive chip. Works using a pulse from a GPIO pin. Count: 2

# Sensors/Peripherals
MCP9808 - Temperature sensing chip, works over I2C, default address is 0x18. Count: 1
NAU7802 - Breakout board from Adafruit, used to get readings from the load cell. Works over I2C, default address is 0x2A. Count: 1
5 kg Load Cell - Available from Adafruit. Count: 1
HCSR04 - Ultrasonic range finder. Works using GPIO pulses. Count: 1
SPH0645LM4H - Microphone breakout board from Adafruit. Works over I2S. 
Mini USB Speaker - Available from Adafruit. Works over USB. Might not work so well, so check out README for a method that works. Count: 1
LCD Screen - We have no idea what this is called! According to Michael, it came from an Ender 3 S1 printer. Works over UART. Count: 1

# Wiring Guide
-- Pi Pin Configuration --
Microphone Chip
    Pi 3v3 -> Microphone 3V
    Pi GND -> Microphone GND
    Pi BCM 18 -> Mic BCLK
    Pi BCM 19 -> Mic LRCL
    Pi BCM 20 -> Mic DOUT
Stepper Motors - Shared DIR, microstepping set to 1/16 (physically soldered)
    Pi BCM 5 -> STEP1
    Pi BCM 6 -> STEP2
    Pi BCM 13 -> DIR
    Pi BCM 26 -> ENABLE
    Pi 3v3 -> A4988 VDD and logic power
    Pi 3v3 -> both microstep pins for each A4988 chip
    Pi GND -> shared A4988 GND
    Pi GND -> shared A4988 GND
    Also should be connected to the 20V power supply 
HC-SR04 Ultrasonic Sensor
    Pi BCM 23 -> TRIG
    Pi BCM 24 -> ECHO
    Pi GND -> GND
    Pi 5V -> VCC
-- I2C Devices --
PCA9685 Boards
    Pi BCM 2 (SDA) -> SDA
    Pi BCM 3 (SCL) -> SCL
    Pi GND -> I2C GND
    Pi 3v3 -> I2C VCC
    6V supply -> V+ (needed for LEDs and servos)
    First PCA9685 board address is 0x40 by default
    Second PCA9685 board address is 0x41 by default (can be set by soldering the address pins on the board)
MCP9808 Temperature Sensor
    Pi BCM 2 (SDA) -> SDA
    Pi BCM 3 (SCL) -> SCL
    Pi GND -> I2C GND
    Pi 3v3 -> I2C VCC
    Default I2C address is 0x18
NAU7802 ADC (For the load cell)
    Pi BCM 2 (SDA) -> SDA
    Pi BCM 3 (SCL) -> SCL
    Pi GND -> I2C GND
    Pi 3v3 -> I2C VCC
    Default I2C address is 0x2A
-- PCA9685 Pin Configuration --
Board 1 (LEDs and DC motors)
    Channel 0 -> Red LED 1
    Channel 1 -> Green LED 1
    Channel 2 -> Blue LED 1
    Channel 3 -> Green LED 2
    Channel 4 -> Red LED 2
    Channel 5 -> Blue LED 2
    Channel 6 -> Milk Tea Pump
    Channel 7 -> Matcha Tea Pump
    Channel 8 -> Taro Tea Pump
    Channel 9 -> Stirring Motor
Board 2 (Servos)
    Channel 0 -> Stirring Servo
    Channel 1 -> Arm Pivot
    Channel 2 -> Arm Elbow
    Channel 3 -> Arm Claw
#-- LCD Display --
    Uses UART - make sure this is enabled!
    PI BCM 14 (TX) -> LCD RX
    PI BCM 15 (RX) -> LCD TX
    Pi GND -> LCD GND
    Pi 5V -> LCD VCC



