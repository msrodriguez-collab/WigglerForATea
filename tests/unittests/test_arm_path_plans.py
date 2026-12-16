import math
from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TESTS_DIR = Path(__file__).resolve().parents[1]
for search_path in (PROJECT_ROOT, TESTS_DIR):
    if str(search_path) not in sys.path:
        sys.path.insert(0, str(search_path))

from components.arm_path_plans import (
    interpolate_hand_segment,
    make_base_inward_path,
    make_right_pocket_pickup_plan,
)
from components.cup_arm import (
    ArmGeometry,
    forward_kinematics,
    solve_path,
)


class ArmPathPlanTests(unittest.TestCase):
    def test_startup_path_reaches_pickup_retract_endpoint(self):
        geometry = ArmGeometry()
        (
            poses,
            _,
            _,
            retract_points,
            _,
            _,
            _,
        ) = make_right_pocket_pickup_plan(geometry)
        start = (0.0, geometry.upper_link_inches + geometry.forearm_inches)
        staging_points = interpolate_hand_segment(
            start, retract_points[-1], point_count=40
        )
        staging_plan = solve_path(
            staging_points, geometry, preferred_elbow_branch=-1
        )

        self.assertEqual(staging_points[0], start)
        self.assertEqual(staging_points[-1], retract_points[-1])
        self.assertEqual(
            (staging_plan[-1].shoulder_deg, staging_plan[-1].elbow_deg),
            poses[0],
        )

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
            release_pose,
            retract_points,
            cup_pose,
            release_index,
            retract_geometry,
        ) = make_right_pocket_pickup_plan(geometry)

        self.assertEqual(cup, (17.25, 12.0))
        self.assertEqual(geometry.upper_left_wire_center, (-7.0, 20.0))
        self.assertIn(cup_pose, poses)
        start_hand = forward_kinematics(*poses[0], geometry)[1]
        self.assertAlmostEqual(start_hand[0], retract_points[-1][0])
        self.assertAlmostEqual(start_hand[1], retract_points[-1][1])
        cup_index = poses.index(cup_pose)
        self.assertLess(cup_index, release_index)
        post_pickup_hand = forward_kinematics(
            *poses[cup_index + 10], geometry
        )[1]
        self.assertAlmostEqual(post_pickup_hand[0], 12.25)
        self.assertAlmostEqual(post_pickup_hand[1], cup[1])
        self.assertEqual(poses[release_index], release_pose)
        release_hand = forward_kinematics(*release_pose, geometry)[1]
        self.assertAlmostEqual(release_hand[0], 0.0)
        self.assertAlmostEqual(release_hand[1], 21.0)
        hand_positions = [
            forward_kinematics(*pose, geometry)[1] for pose in poses
        ]
        elbow_positions = [
            forward_kinematics(*pose, geometry)[0] for pose in poses
        ]
        self.assertTrue(
            all(
                hand[0] >= geometry.minimum_hand_x_inches
                for hand in hand_positions
            )
        )
        self.assertTrue(
            any(
                elbow[0] < geometry.minimum_hand_x_inches
                for elbow in elbow_positions
            )
        )
        self.assertEqual(retract_points[0], release_hand)
        self.assertEqual(retract_points[10], (-3.0, 21.0))
        self.assertEqual(retract_points[30], (-3.0, 17.0))
        self.assertEqual(retract_points[45], (-6.0, 17.0))
        self.assertEqual(retract_points[55], (-4.0, 16.0))
        self.assertEqual(retract_points[-1], (0.0, 14.0))
        self.assertEqual(
            min(point[0] for point in retract_points),
            retract_geometry.minimum_hand_x_inches,
        )
        self.assertLess(
            retract_geometry.minimum_hand_x_inches,
            geometry.minimum_hand_x_inches,
        )
        retract_plan = solve_path(
            retract_points, retract_geometry, preferred_elbow_branch=-1
        )
        self.assertTrue(all(solution.usable for solution in retract_plan))
        self.assertAlmostEqual(poses[0][0], retract_plan[-1].shoulder_deg)
        self.assertAlmostEqual(poses[0][1], retract_plan[-1].elbow_deg)

        contracted_hand = retract_points[-1]
        self.assertLess(math.hypot(*release_hand), 24.0)
        self.assertLess(math.hypot(*contracted_hand), math.hypot(*release_hand))


if __name__ == "__main__":
    unittest.main()
