from components.pca9685 import PCA9685
import time
#hexcodes for LEDs
colors = {
    "taro": 0x8E0AF2,
    "matcha": 0x76A635,
    "milk": 0xFFFFFF,

    "red": 0xFF0000,
    "yellow": 0xFFD900
}

boba_amount_converter = {
    "none"  : 0,
    "small" : 360,
    "medium": 720,
    "large" : 1080,
}
FLAVOR_LED_CHANNELS = (0, 1, 2)
INDICATOR_LED_CHANNELS = (3, 4, 5)
ledboard = PCA9685(address=0x41)

try:
    flavor_led = ledboard.put_led(*FLAVOR_LED_CHANNELS)
    indicator_led = ledboard.put_led(*INDICATOR_LED_CHANNELS)
    indicator_led.set_color(colors["red"])
    flavor_led.set_color(colors["taro"])
    time.sleep(10)
finally: 
    ledboard.cleanup()

