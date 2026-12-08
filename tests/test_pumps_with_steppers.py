from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.pca9685 import PCA9685
from components.a4988_stepper import A4988_Double_Stepper

# --- Stepper GPIO Pins (matching main.py) ---
TURNTABLE = 5
AUGER     = 6
DIR       = 13
ENABLE    = 26

# --- PCA9685 Board (0x41) Channels ---
PCA_ADDRESS = 0x41
PCA_FREQ_HZ = 1000

FLAVOR_LED_CHANNELS    = (0, 1, 2)
INDICATOR_LED_CHANNELS = (3, 4, 5)

MILK_PUMP   = 6
MATCHA_PUMP = 7
TARO_PUMP   = 8

# --- Test Timing & Speed ---
PUMP_RUN_SECONDS   = 3.0    # How long each pump runs
PAUSE_BETWEEN_PUMPS = 2.0   # Settling pause between pumps
PUMP_SPEED_PCT     = 100    # 0 to 100% PWM duty cycle

COLORS = {
    "milk":   0xFFFFFF,
    "matcha": 0x76A635,
    "taro":   0x8E0AF2,
    "active": 0xFFD900,  # Yellow while a pump is running
    "idle":   0x00FF00,  # Green between pumps
    "off":    0x000000,
}


def main():
    print("Initializing A4988 steppers and PCA9685 pump board...")
    steppers = A4988_Double_Stepper(DIR, TURNTABLE, AUGER, ENABLE)
    turntable = steppers.motor1()
    auger = steppers.motor2()

    # Explicitly disable A4988 MOSFET outputs (EN = HIGH) before touching pumps
    steppers.off()

    led_motor_board = PCA9685(address=PCA_ADDRESS, frequency=PCA_FREQ_HZ)
    flavor_led    = led_motor_board.put_led(*FLAVOR_LED_CHANNELS)
    indicator_led = led_motor_board.put_led(*INDICATOR_LED_CHANNELS)

    pumps = [
        ("milk",   "Milk Tea Pump (Ch 6)",   led_motor_board.put_motor(MILK_PUMP)),
        ("matcha", "Matcha Tea Pump (Ch 7)", led_motor_board.put_motor(MATCHA_PUMP)),
        ("taro",   "Taro Tea Pump (Ch 8)",   led_motor_board.put_motor(TARO_PUMP)),
    ]

    # Make sure every pump starts OFF
    for _, _, pump in pumps:
        pump.set_speed(0)

    try:
        # Optional quick baseline check: confirm steppers work when commanded, then lock OFF
        choice = input(
            "\nPress Enter to test pumps ONLY (steppers locked OFF), "
            "or type 's' + Enter to jog each stepper 15 deg first: "
        ).strip().lower()

        if choice == "s":
            print("Jogging turntable +15 deg, then disabling...")
            turntable.turn(15, 112.5)
            time.sleep(0.5)
            print("Jogging auger +15 deg, then disabling...")
            auger.turn(15, 112.5)
            steppers.off()
            time.sleep(1.0)

        input(
            "\nPlace a catch cup under all 3 pump tubes.\n"
            "Verify both NEMA 17 shafts spin freely by hand (zero holding torque), "
            "then press Enter to start the pump sequence..."
        )

        for index, (flavor_key, label, pump) in enumerate(pumps, start=1):
            print(f"\n[{index}/3] Testing {label} at {PUMP_SPEED_PCT}% for {PUMP_RUN_SECONDS}s...")
            print("      -> Watch turntable & auger shafts for ANY twitching or hum!")

            # Reinforce stepper lockout right before pump start
            steppers.off()
            flavor_led.set_color(COLORS[flavor_key])
            indicator_led.set_color(COLORS["active"])

            pump.set_speed(PUMP_SPEED_PCT)
            try:
                time.sleep(PUMP_RUN_SECONDS)
            finally:
                pump.set_speed(0)

            indicator_led.set_color(COLORS["idle"])
            print(f"      -> {label} OFF. Pausing {PAUSE_BETWEEN_PUMPS}s...")
            time.sleep(PAUSE_BETWEEN_PUMPS)

        print("\nSequence complete! All 3 pumps tested one at a time.")

    except KeyboardInterrupt:
        print("\nTest interrupted by user — stopping all pumps immediately.")
    finally:
        for _, _, pump in pumps:
            pump.set_speed(0)
        flavor_led.set_color(COLORS["off"])
        indicator_led.set_color(COLORS["off"])
        steppers.off()  # Keep BCM 26 driven HIGH so A4988 stays disabled
        led_motor_board.cleanup()


if __name__ == "__main__":
    main()
