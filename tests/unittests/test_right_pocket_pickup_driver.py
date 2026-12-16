from pathlib import Path
import sys
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.cup_arm import ArmGeometry
from components.right_pocket_pickup_driver import RightPocketPickupDriver


class FakeArm:
    def __init__(self, current_joint_angles=(0.0, 0.0)):
        self.geometry = ArmGeometry()
        self.current_joint_angles = current_joint_angles
        self.events = []

    def move_along_path(self, points, **kwargs):
        self.events.append(("path", points, kwargs))

    def set_joint_angles(self, shoulder, elbow):
        self.events.append(("joints", shoulder, elbow))

    def set_gripper_angle(self, angle):
        self.events.append(("gripper", angle))


class RightPocketPickupDriverTests(unittest.TestCase):
    def test_run_stages_arm_picks_up_cup_and_retracts(self):
        arm = FakeArm()

        with patch("components.right_pocket_pickup_driver.time.sleep"):
            RightPocketPickupDriver(arm).run()

        path_events = [event for event in arm.events if event[0] == "path"]
        self.assertEqual(len(path_events), 3)
        self.assertEqual(path_events[0][1][0], (0.0, 24.0))
        self.assertEqual(path_events[0][1][-1], (0.0, 14.0))
        self.assertEqual(path_events[1][1][0], (0.0, 21.0))
        self.assertEqual(path_events[2][1][-1], (0.0, 14.0))

        gripper_angles = [
            event[1] for event in arm.events if event[0] == "gripper"
        ]
        self.assertEqual(gripper_angles, [-90.0, 0.0, -90.0, 0.0])

    def test_run_requires_a_known_start_pose(self):
        arm = FakeArm(current_joint_angles=None)

        with self.assertRaisesRegex(RuntimeError, "known joint pose"):
            RightPocketPickupDriver(arm).run()

        self.assertEqual(arm.events, [])


if __name__ == "__main__":
    unittest.main()
