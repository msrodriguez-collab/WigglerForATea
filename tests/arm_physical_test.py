"""Interactively verify arm-servo directions on a real PCA9685.

Run this manually on the Raspberry Pi; it is deliberately not a unittest and
does not run during test discovery.
"""

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TEST_DELTA_DEG = 10.0
GRIPPER_TEST_CENTER_DEG = -45.0
PAUSE_SECONDS = 0.5


def _confirm_or_quit(message):
    response = input(f"{message} [Enter=continue, q=quit] ").strip().lower()
    if response == "q":
        raise KeyboardInterrupt("Stopped by operator")


def _set_test_pose(arm, shoulder, elbow, gripper):
    arm.set_calibrated_angle_for_test("shoulder", shoulder)
    arm.set_calibrated_angle_for_test("elbow", elbow)
    arm.set_calibrated_angle_for_test("gripper", gripper)


def _move_and_pause(arm, shoulder, elbow, gripper, label):
    print(f"\n{label}")
    _set_test_pose(arm, shoulder, elbow, gripper)
    print(
        f"  Calibrated angles: shoulder {shoulder:+.1f}°, "
        f"elbow {elbow:+.1f}°, gripper {gripper:+.1f}°."
    )
    import time

    time.sleep(PAUSE_SECONDS)
    _confirm_or_quit("Observe the movement")


def _test_joint(arm, name):
    _confirm_or_quit(
        f"Ready to test {name}. Keep clear of pinch points and watch the horn."
    )

    if name == "shoulder":
        cw = (-TEST_DELTA_DEG, 0.0, 0.0)
        ccw = (TEST_DELTA_DEG, 0.0, 0.0)
        cw_note = "Shoulder CW from horn side"
        ccw_note = "Shoulder CCW from horn side"
    elif name == "elbow":
        cw = (0.0, -TEST_DELTA_DEG, 0.0)
        ccw = (0.0, TEST_DELTA_DEG, 0.0)
        cw_note = "Elbow CW from above"
        ccw_note = "Elbow CCW from above"
    else:
        cw = (0.0, 0.0, GRIPPER_TEST_CENTER_DEG + TEST_DELTA_DEG)
        ccw = (0.0, 0.0, GRIPPER_TEST_CENTER_DEG - TEST_DELTA_DEG)
        cw_note = "Gripper CW viewed from horn side"
        ccw_note = "Gripper CCW viewed from horn side"

    _move_and_pause(arm, *cw, cw_note)
    gripper_center = GRIPPER_TEST_CENTER_DEG if name == "gripper" else 0.0
    _move_and_pause(
        arm, 0.0, 0.0, gripper_center, f"Return to center after {name} CW"
    )
    _move_and_pause(arm, *ccw, ccw_note)
    _move_and_pause(
        arm, 0.0, 0.0, gripper_center, f"Return to center after {name} CCW"
    )


def run_direction_test(arm):
    for joint in ("shoulder", "elbow", "gripper"):
        _test_joint(arm, joint)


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
        board = PCA9685(address=args.address, frequency=50)
        arm = CupArm(
            board,
            shoulder_channel=args.shoulder_channel,
            elbow_channel=args.elbow_channel,
            gripper_channel=args.gripper_channel,
        )

        print(
            "Physical direction check: arm joints use zero-degree centers; "
            "the gripper is tested around -45 degrees."
        )
        print(
            "This is not a full-range or load test. Verify the horn starts "
            "near center; test mode uses the default calibration and bypasses "
            "arm joint limits. Stop immediately if anything binds."
        )
        _confirm_or_quit(
            "Confirm the robot is supported, unloaded, clear of people, "
            "and the servo supply is connected"
        )

        _set_test_pose(arm, 0.0, 0.0, 0.0)
        run_direction_test(arm)
    finally:
        if arm is not None:
            arm.cleanup()
        if board is not None:
            board.cleanup()
        print("PCA9685 outputs stopped and board closed.")


if __name__ == "__main__":
    main()
