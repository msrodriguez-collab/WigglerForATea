from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.pca9685 import PCA9685
from components.hcsr04 import HCSR04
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
ultrasonic_sensor = HCSR04()
count = 0
try:
    while True:
        ultrasonic_sensor.wait_for_presence()
        count += 1
        print(f"presence detected! Count = {count}")
        flavor_led = ledboard.put_led(*FLAVOR_LED_CHANNELS)
        indicator_led = ledboard.put_led(*INDICATOR_LED_CHANNELS)
        indicator_led.set_color(colors["red"])
        flavor_led.set_color(colors["taro"])
        time.sleep(0.2)
    time.sleep(10)
finally: 
    ledboard.cleanup()

