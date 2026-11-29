from components.pca9685 import PCA9685Board

pca = PCA9685Board(address=0x41)
pca.set_duty_cycle(0, 0x7FFF)  # Set channel 0 to 50% duty cycle
print(pca.read_duty_cycle(0))  # Read the duty cycle of channel 0 and print it
pca.cleanup()  # Clean up the PCA9685 board and I2C connection