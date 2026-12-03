"""Numbered, interactive physical tests for the cup arm on a Raspberry Pi."""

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

from arm_path_plans import make_base_inward_path, make_right_pocket_pickup_plan
from arm_physical_test import run_direction_test
from components.cup_arm import solve_path


FRAME_DELAY_SECONDS = 0.07


def _confirm(message):
    response = input(f"{message} [Enter=continue, q=quit] ").strip().lower()
    if response == "q":
        raise KeyboardInterrupt("Stopped by operator")


def _select_test():
    print("\nCup arm physical tests")
    print("1. Check shoulder, elbow, and gripper directions (10 degrees)")
    print("2. Move the cup straight toward the base, then back out")
    print("3. Right-pocket cup pickup and pull-out")
    print("4. Exit")
    while True:
        selection = input("Select a test number: ").strip()
        if selection in ("1", "2", "3", "4"):
            return int(selection)
        print("Enter 1, 2, 3, or 4.")


def _read_gripper_angle(label, arm):
    while True:
        value = input(
            f"Enter the previously verified {label} gripper angle "
            f"({arm.gripper.min_angle:g} to {arm.gripper.max_angle:g} degrees, "
            "or q to cancel): "
        ).strip()
        if value.lower() == "q":
            raise KeyboardInterrupt("Stopped by operator")
        try:
            angle = float(value)
        except ValueError:
            print("Enter a number.")
            continue
        if not math.isfinite(angle) or not (
            arm.gripper.min_angle <= angle <= arm.gripper.max_angle
        ):
            print("That angle is outside the configured servo range.")
            continue
        return angle


def _run_base_inward_test(arm):
    points = make_base_inward_path(arm.geometry)
    plan = solve_path(points, arm.geometry, preferred_elbow_branch=-1)
    print(
        f"Planned straight hand path: {points[0]} inches to {points[-1]} inches "
        f"and back ({len(points)} IK poses each way)."
    )
    print(
        f"The default path is from {points[0][1]:g} inches out to "
        f"{points[-1][1]:g} inches from the base."
    )
    _confirm(
        "Unload the gripper, clear the whole path, and place the arm in its "
        "straight-forward zero pose"
    )
    print(
        "First IK pose: shoulder "
        f"{plan[0].shoulder_deg:.1f} degrees, elbow {plan[0].elbow_deg:.1f} "
        "degrees. Moving inward now."
    )
    arm.move_along_path(points, delay_s=FRAME_DELAY_SECONDS)
    _confirm(
        f"The hand should now be {points[-1][1]:g} inches from the base; "
        "check clearance"
    )
    arm.move_along_path(tuple(reversed(points)), delay_s=FRAME_DELAY_SECONDS)
    print("Returned along the same straight path.")


def _run_right_pocket_pickup(arm):
    poses, cup, retreat, clearance, cup_pose = make_right_pocket_pickup_plan(
        arm.geometry
    )
    cup_index = next(
        index
        for index, pose in enumerate(poses)
        if math.isclose(pose[0], cup_pose[0], abs_tol=1e-6)
        and math.isclose(pose[1], cup_pose[1], abs_tol=1e-6)
    )
    open_angle = _read_gripper_angle("open", arm)
    closed_angle = _read_gripper_angle("closed", arm)
    if math.isclose(open_angle, closed_angle, abs_tol=1e-6):
        raise ValueError("Open and closed gripper angles must be different")

    print(
        f"Target {cup}; pull-out waypoint {retreat}; final clearance {clearance}."
    )
    print(
        "This physical route uses the same IK-checked path as the pickup "
        "simulation. Obstacle and wire clearances are estimates."
    )
    _confirm(
        "Use a lightweight test cup; place it at the target, verify the arm "
        "starts straight-forward, and ensure the route is physically clear"
    )

    arm.set_gripper_servo_position(open_angle)
    for index, (shoulder, elbow) in enumerate(poses):
        arm.set_joint_angles(shoulder, elbow)
        time.sleep(FRAME_DELAY_SECONDS)
        if index == cup_index:
            _confirm(
                "The gripper is at the cup. Confirm alignment and keep hands "
                "clear; Enter will close it using your verified angle"
            )
            arm.set_gripper_servo_position(closed_angle)
            time.sleep(0.5)

    _confirm(
        "The arm reached the pull-out clearance. Support the cup; Enter will "
        "open the gripper"
    )
    arm.set_gripper_servo_position(open_angle)
    _confirm("Remove the cup and support the arm before stopping servo outputs")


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

    selection = _select_test()
    if selection == 4:
        return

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
        if selection == 1:
            _confirm(
                "Unload and support the arm; keep clear of all pinch points"
            )
            arm.shoulder.set_pos(0)
            arm.elbow.set_pos(0)
            arm.set_gripper_servo_position(0)
            run_direction_test(arm)
        elif selection == 2:
            _run_base_inward_test(arm)
        elif selection == 3:
            _run_right_pocket_pickup(arm)
    except KeyboardInterrupt:
        print("\nTest stopped.")
    finally:
        if arm is not None:
            print("Stopping servo outputs. Support the arm and remove any load.")
            arm.cleanup()
        if board is not None:
            board.cleanup()
            print("PCA9685 closed.")


if __name__ == "__main__":
    main()
