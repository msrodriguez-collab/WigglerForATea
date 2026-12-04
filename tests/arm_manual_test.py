"""Manually command one cup-arm servo and inspect its physical movement."""

import argparse
import math

from pathlib import Path
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
for search_path in (PROJECT_ROOT, TESTS_DIR):
    if str(search_path) not in sys.path:
        sys.path.insert(0, str(search_path))


def _confirm_ready():
    response = input(
        "Support and unload the arm, clear the motion area, then press Enter "
        "to continue (q to quit): "
    ).strip().lower()
    if response == "q":
        raise KeyboardInterrupt("Stopped by operator")


def _select_servo():
    print("\nManual servo test")
    print("1. Shoulder")
    print("2. Elbow")
    print("3. Gripper")
    print("4. Exit")
    while True:
        selection = input("Select a servo number: ").strip()
        if selection in ("1", "2", "3", "4"):
            return int(selection)
        print("Enter 1, 2, 3, or 4.")


def _read_angle(servo):
    while True:
        value = input(
            f"Servo-command angle in degrees "
            f"[{servo.min_angle:g} to {servo.max_angle:g}] (q to cancel): "
        ).strip()
        if value.lower() == "q":
            return None
        try:
            angle = float(value)
        except ValueError:
            print("Enter a numeric angle or q.")
            continue
        if not math.isfinite(angle):
            print("Angle must be finite.")
            continue
        if not servo.min_angle <= angle <= servo.max_angle:
            print(
                f"Angle must be between {servo.min_angle:g} and "
                f"{servo.max_angle:g} degrees."
            )
            continue
        return angle


def _pulse_width_us(servo, angle):
    fraction = (angle - servo.min_angle) / (
        servo.max_angle - servo.min_angle
    )
    return servo.min_pulse_us + fraction * (
        servo.max_pulse_us - servo.min_pulse_us
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--address",
        type=lambda value: int(value, 0),
        default=0x40,
        help="PCA9685 I2C address (default: 0x40)",
    )
    parser.add_argument("--shoulder-channel", type=int, default=13)
    parser.add_argument("--elbow-channel", type=int, default=14)
    parser.add_argument("--gripper-channel", type=int, default=15)
    args = parser.parse_args()

    from components.cup_arm import CupArm
    from components.pca9685 import PCA9685

    board = None
    arm = None
    try:
        _confirm_ready()
        board = PCA9685(address=args.address, frequency=50)
        arm = CupArm(
            board,
            shoulder_channel=args.shoulder_channel,
            elbow_channel=args.elbow_channel,
            gripper_channel=args.gripper_channel,
        )
        servos = {
            1: ("Shoulder", arm.shoulder),
            2: ("Elbow", arm.elbow),
            3: ("Gripper", arm.gripper),
        }

        while True:
            selection = _select_servo()
            if selection == 4:
                return

            name, servo = servos[selection]
            angle = _read_angle(servo)
            if angle is None:
                continue

            pulse = _pulse_width_us(servo, angle)
            servo.set_pos(angle)
            print(
                f"{name} channel {servo.channel}: commanded "
                f"{angle:+.1f} degrees directly, pulse {pulse:.0f} us."
            )
            print(
                "This is the commanded position, not a sensor measurement "
                "of the servo shaft."
            )
    except KeyboardInterrupt:
        print("\nTest stopped.")
    finally:
        if arm is not None:
            print("Stopping servo outputs. Support the arm before cleanup.")
            arm.cleanup()
        if board is not None:
            board.cleanup()
            print("PCA9685 closed.")


if __name__ == "__main__":
    main()
