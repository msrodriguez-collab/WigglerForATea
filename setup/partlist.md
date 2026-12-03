# Parts List
This contains both a parts list and a wiring guide. 

# Power
HUSB238 - USB-C power delivery breakout board. Count: 1
XL4016E1 - Buck Converter for various voltage levels. Count: 3

# Powered Parts
NEMA-17 Stepper - Stepper motor used for turntable and auger control. Count: 2
DC Water Pumps - 3-6V DC water pumps for the tea, not sure what the part name is. We used these: https://www.amazon.com/dp/B09PJZQHWY?ref=ppx_yo2ov_dt_b_fed_asin_title. Count: 3
SG90 micro servo motors - Used for the arm and stirrer. Count: 4
DC motor - Just a standard brushed DC motor, for the stirrer. Count: 1
RGB LED - One for the progress indicator, one for the flavor indicator. Count: 2

# Driver Boards
PCA9685 Breakout - Any breakout board will do. Works over I2C, default address is 0x40. The second can be set to another address by soldering. Count: 2
A4988 - Stepper motor drive chip. Works using a pulse from a GPIO pin. Count: 

# Sensors/Peripherals
MCP9808 - Temperature sensing chip, works over I2C, default address is 0x18. Count: 1
NAU7802 - Breakout board from Adafruit, used to get readings from the load cell. Works over I2C, default address is 0x2A. Count: 1
5 kg Load Cell - Available from Adafruit. Count: 1
HCSR04 - Ultrasonic range finder. Works using GPIO pulses. Count: 1
SPH0645LM4H - Microphone breakout board from Adafruit. Works over I2S. 
Mini USB Speaker - Available from Adafruit. Works over USB. Might not work so well, so check out README for a method that works. Count: 1
LCD Screen - We have no idea what this is called! According to Michael, it came from an Ender 3 S1 printer. Works over UART. Count: 1

# Wiring Guide




