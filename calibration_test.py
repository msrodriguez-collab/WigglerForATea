import json
import time
from components.nau7802 import NAU7802

CALIBRATION_FILE = "scale_config.json"
POLL_INTERVAL_S = 1.0  # Print every ~1 second


def main():
    scale = NAU7802()
    try:
        with open(CALIBRATION_FILE, "r") as f:
            config = json.load(f)

        scale._zero_offset = config["zero_offset"]
        scale._calibration_factor = config["calibration_factor"]
        empty_cup_pct = config["empty_cup_pct"]

        input("Make sure NO cup is on the scale, then press Enter to zero...")
        scale.tare(samples=15)
        print("Scale zeroed. Reading cup fullness every second (Ctrl+C to stop):\n")

        while True:
            pct = scale.read_weight(samples=10)

            if pct < (empty_cup_pct * 0.5):
                status = "No cup detected"
            elif pct >= 100.0:
                status = "Full"
            else:
                status = "Cup detected"

            print(f"Cup fullness: {pct:5.1f}%  ({status})")
            time.sleep(POLL_INTERVAL_S)

    except FileNotFoundError:
        print(f"Error: '{CALIBRATION_FILE}' not found. Run calibrate_scale.py first.")
    except KeyboardInterrupt:
        print("\nTest stopped.")
    finally:
        scale.cleanup()


if __name__ == "__main__":
    main()
