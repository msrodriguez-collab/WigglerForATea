"""Physical driver for the right-pocket cup pickup and release sequence."""

import math
import time

from components.arm_path_plans import (
    interpolate_hand_segment,
    make_right_pocket_pickup_plan,
)
from components.cup_arm import forward_kinematics


class RightPocketPickupDriver:
    """Run the right-pocket pickup sequence using an initialized cup arm."""

    def __init__(self, arm):
        self.arm = arm

    def run(self):
        (
            poses,
            cup,
            release_pose,
            retract_points,
            cup_pose,
            release_index,
            retract_geometry,
        ) = make_right_pocket_pickup_plan(self.arm.geometry)
        cup_index = next(
            index
            for index, pose in enumerate(poses)
            if math.isclose(pose[0], cup_pose[0], abs_tol=1e-6)
            and math.isclose(pose[1], cup_pose[1], abs_tol=1e-6)
        )

        print(
            f"Picking up cup at {cup}; carrying to release point {release_pose}."
        )
        if self.arm.current_joint_angles is None:
            raise RuntimeError(
                "Cup arm must have a known joint pose before pickup"
            )
        start_hand = forward_kinematics(
            *self.arm.current_joint_angles, self.arm.geometry
        )[1]
        self.arm.move_along_path(
            interpolate_hand_segment(
                start_hand, retract_points[-1], point_count=40
            ),
            delay_s=0.04 / 1.5,
        )
        self.arm.set_gripper_angle(-90.0)
        time.sleep(0.5)
        for index, (shoulder, elbow) in enumerate(poses):
            self.arm.set_joint_angles(shoulder, elbow)
            time.sleep(0.04 / 1.5)
            if index == cup_index:
                self.arm.set_gripper_angle(0.0)
                time.sleep(0.5)
            if index == release_index:
                self.arm.set_gripper_angle(-90.0)
                time.sleep(0.5)

        midpoint = len(retract_points) // 2
        self.arm.move_along_path(
            retract_points[: midpoint + 1],
            delay_s=0.04 / 1.5,
            geometry=retract_geometry,
        )
        self.arm.set_gripper_angle(0.0)
        self.arm.move_along_path(
            retract_points[midpoint:],
            delay_s=0.04 / 1.5,
            geometry=retract_geometry,
        )
        print("Cup released; arm retracted.")
