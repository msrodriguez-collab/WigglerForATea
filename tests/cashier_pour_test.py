"""Safely run Cashier.pour_tea against the selected physical tea pump."""

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
PROJECT_CONFIG_FILE = PROJECT_ROOT / "config.json"
PUMP_CHANNELS = {
    "milk": 6,
    "matcha": 7,
    "taro": 8,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flavor", choices=tuple(PUMP_CHANNELS))
    args = parser.parse_args()

    from components.nau7802 import NAU7802
    from components.pca9685 import PCA9685
    from interface.cashier import Cashier

    scale = None
    board = None
    pump = None
    try:
        scale = NAU7802()
        board = PCA9685(address=0x41, frequency=1000)
        pump = board.put_motor(PUMP_CHANNELS[args.flavor])
        pump.set_speed(0)

        # Set up only the hardware state used by pour_tea; skip voice devices.
        cashier = Cashier.__new__(Cashier)
        cashier.scale = scale
        cashier.pumps = {args.flavor: pump}
        cashier.empty_cup_pct = None
        cashier._load_scale_calibration(PROJECT_CONFIG_FILE)

        print(
            "Scale tared. Place an empty cup on the scale under the "
            f"{args.flavor} nozzle, then press Enter."
        )
        input()
        start_pct = scale.read_weight(samples=5)
        minimum_cup_pct = cashier.empty_cup_pct * 0.5
        cutoff_pct = cashier.TARGET_FULL_PCT - cashier.IN_FLIGHT_OFFSET_PCT
        print(f"Starting scale reading: {start_pct:.1f}%")
        if start_pct < minimum_cup_pct:
            raise RuntimeError(
                f"No cup detected: {start_pct:.1f}% is below the "
                f"{minimum_cup_pct:.1f}% minimum. Pump not started."
            )
        if start_pct >= cutoff_pct:
            raise RuntimeError(
                f"Reading is already at the {cutoff_pct:.1f}% cutoff. "
                "Pump not started."
            )

        confirmation = input(
            f"Ensure the cup is empty, the nozzle is over it, and the pump "
            f"can run for up to {cashier.MAX_DISPENSE_TIME:.0f} seconds. "
            "Type POUR to start: "
        ).strip()
        if confirmation != "POUR":
            print("Pour test cancelled.")
            return

        cashier.pour_tea(args.flavor)
        final_pct = scale.read_weight(samples=10)
        print(f"Test complete. Final scale reading: {final_pct:.1f}%.")
    finally:
        try:
            if pump is not None:
                pump.set_speed(0)
        finally:
            try:
                if scale is not None:
                    scale.cleanup()
            finally:
                if board is not None:
                    board.cleanup()


if __name__ == "__main__":
    main()
