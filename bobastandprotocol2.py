from components import pca9685, stepper

# -- Pin Configuration --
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
# -- End of Pin Configuration --