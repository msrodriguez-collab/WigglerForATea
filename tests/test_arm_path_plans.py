import math
from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
for search_path in (PROJECT_ROOT, TESTS_DIR):
    if str(search_path) not in sys.path:
        sys.path.insert(0, str(search_path))

from arm_path_plans import make_base_inward_path, make_right_pocket_pickup_plan
from components.cup_arm import (
    ArmGeometry,
    forward_kinematics,
    solve_path,
)


class ArmPathPlanTests(unittest.TestCase):
    def test_base_inward_path_moves_straight_toward_base_and_is_reachable(self):
        geometry = ArmGeometry()
        points = make_base_inward_path(geometry)
        plan = solve_path(points, geometry, preferred_elbow_branch=-1)

        self.assertEqual(points[0], (0.0, 24.0))
        self.assertEqual(points[-1][0], 0.0)
        self.assertAlmostEqual(points[-1][1], 21.6)
        self.assertTrue(
            all(
                math.hypot(*points[index + 1])
                < math.hypot(*points[index])
                for index in range(len(points) - 1)
            )
        )
        self.assertTrue(all(solution.usable for solution in plan))
        for solution, point in zip(plan, points):
            _, hand = forward_kinematics(
                solution.shoulder_deg, solution.elbow_deg, geometry
            )
            self.assertAlmostEqual(hand[0], point[0], places=7)
            self.assertAlmostEqual(hand[1], point[1], places=7)

    def test_right_pocket_plan_includes_reach_grab_and_pullout_poses(self):
        geometry = ArmGeometry()
        (
            poses,
            cup,
            extended_pose,
            retract_points,
            cup_pose,
            release_index,
        ) = make_right_pocket_pickup_plan(geometry)

        self.assertEqual(cup, (18.0, 14.0))
        self.assertEqual(extended_pose, (-45.0, -10.0))
        self.assertEqual(poses[0], (0.0, 0.0))
        self.assertIn(cup_pose, poses)
        cup_index = poses.index(cup_pose)
        self.assertLess(cup_index, release_index)
        self.assertEqual(poses[release_index], extended_pose)
        extended_hand = forward_kinematics(*extended_pose, geometry)[1]
        self.assertEqual(retract_points[0], extended_hand)
        self.assertAlmostEqual(retract_points[-1][0], retract_points[0][0] - 2.0)
        self.assertAlmostEqual(retract_points[-1][1], retract_points[0][1] - 1.5)
        self.assertTrue(
            all(
                retract_points[index + 1][0] < retract_points[index][0]
                for index in range(20)
            )
        )
        self.assertTrue(
            all(
                math.isclose(retract_points[index + 1][0], retract_points[20][0])
                and retract_points[index + 1][1] < retract_points[index][1]
                for index in range(20, len(retract_points) - 1)
            )
        )
        retract_plan = solve_path(
            retract_points, geometry, preferred_elbow_branch=-1
        )
        self.assertTrue(all(solution.usable for solution in retract_plan))

        _, cup_hand = forward_kinematics(*cup_pose, geometry)
        contracted_hand = retract_points[-1]
        self.assertGreater(math.hypot(*extended_hand), math.hypot(*cup_hand))
        self.assertLess(math.hypot(*contracted_hand), math.hypot(*extended_hand))


if __name__ == "__main__":
    unittest.main()
