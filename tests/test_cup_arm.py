import math
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.cup_arm import (
    ArmGeometry,
    CupArm,
    DEFAULT_JOINT_LIMITS,
    SERVO_COMMANDS_PER_JOINT_DEGREE,
    circular_path,
    forward_kinematics,
    inverse_kinematics,
    parabolic_path,
    solve_path,
)


class _RecordingServo:
    def __init__(self, pca, channel, **options):
        self.angle = None
        self.options = options
        self.max_angle = options["max_angle"]

    def set_pos(self, angle):
        self.angle = angle

    def stop(self):
        pass


class CupArmKinematicsTests(unittest.TestCase):
    def test_straight_zero_pose_and_inverse_kinematics(self):
        elbow, hand = forward_kinematics(0, 0)
        self.assertAlmostEqual(elbow[0], 0)
        self.assertAlmostEqual(elbow[1], 12)
        self.assertAlmostEqual(hand[0], 0)
        self.assertAlmostEqual(hand[1], 24)

        result = inverse_kinematics(hand)
        self.assertEqual(result.mathematical_solution_count, 1)
        self.assertEqual(len(result.usable_solutions), 1)

    def test_outer_target_has_one_usable_elbow_branch(self):
        result = inverse_kinematics((0, 21.5))

        self.assertEqual(result.mathematical_solution_count, 2)
        self.assertEqual(len(result.usable_solutions), 1)
        self.assertEqual(result.usable_solutions[0].elbow_branch, -1)
        self.assertTrue(
            all(
                solution.elbow_position[0] <= solution.hand_position[0] + 1e-8
                for solution in result.solutions
                if solution.usable
            )
        )

    def test_110_degree_joint_limits_reach_near_but_not_at_ten_inches(self):
        self.assertEqual(
            DEFAULT_JOINT_LIMITS,
            ((-110.0, 110.0), (-110.0, 110.0)),
        )
        self.assertAlmostEqual(
            110.0 * SERVO_COMMANDS_PER_JOINT_DEGREE, 90.0
        )
        near_target = inverse_kinematics((0, 14.5))
        self.assertEqual(len(near_target.usable_solutions), 1)
        self.assertLess(abs(near_target.usable_solutions[0].elbow_deg), 110)

        ten_inch_target = inverse_kinematics((0, 10))
        self.assertEqual(ten_inch_target.usable_solutions, ())
        self.assertTrue(
            any(
                "elbow angle outside configured limits" in solution.rejection_reasons
                for solution in ten_inch_target.solutions
            )
        )

    def test_obstacle_at_ten_twenty_rejects_a_pose_through_it(self):
        result = inverse_kinematics((10, 20))

        self.assertEqual(result.mathematical_solution_count, 2)
        self.assertEqual(result.usable_solutions, ())
        self.assertTrue(
            all(
                "right-side obstacle" in solution.rejection_reasons[0]
                for solution in result.solutions
            )
        )

    def test_upper_left_wire_keepout_rejects_a_pose(self):
        geometry = ArmGeometry(obstacle_center=None)
        expected_angles = (20.0, -30.0)
        _, target = forward_kinematics(*expected_angles, geometry=geometry)
        result = inverse_kinematics(target, geometry)
        matching = next(
            solution
            for solution in result.solutions
            if math.isclose(
                solution.shoulder_deg, expected_angles[0], abs_tol=1e-7
            )
            and math.isclose(solution.elbow_deg, expected_angles[1], abs_tol=1e-7)
        )

        self.assertIn(
            "arm would enter the upper-left wire keepout",
            matching.rejection_reasons,
        )

    def test_left_edge_rejects_hand_but_not_elbow(self):
        geometry = ArmGeometry(minimum_hand_x_inches=-2)
        result = inverse_kinematics((-3, 12), geometry)

        self.assertEqual(result.mathematical_solution_count, 2)
        self.assertTrue(
            all(
                "hand would cross the left table edge" in solution.rejection_reasons
                for solution in result.solutions
            )
        )

    def test_unreachable_and_fully_folded_targets_are_reported(self):
        self.assertEqual(inverse_kinematics((0, 25)).solutions, ())

        folded = inverse_kinematics((0, 0))
        self.assertTrue(folded.infinitely_many_solutions)
        self.assertTrue(math.isinf(folded.mathematical_solution_count))

    def test_small_circular_path_has_continuous_safe_ik(self):
        points = circular_path((0, 22.5), radius_inches=1, point_count=48)
        self.assertEqual(points[0], points[-1])

        plan = solve_path(points, preferred_elbow_branch=-1)
        self.assertEqual(len(plan), len(points))
        self.assertTrue(all(solution.usable for solution in plan))
        self.assertTrue(all(solution.elbow_branch == -1 for solution in plan))
        for solution, point in zip(plan, points):
            self.assertAlmostEqual(solution.hand_position[0], point[0], places=7)
            self.assertAlmostEqual(solution.hand_position[1], point[1], places=7)

    def test_parabolic_path_keeps_requested_endpoints(self):
        points = parabolic_path((0, 24), (12, 12), point_count=41)
        self.assertEqual(points[0], (0, 24))
        self.assertEqual(points[-1], (12, 12))
        self.assertGreater(points[20][1], 18)

    def test_forward_and_inverse_round_trip(self):
        expected = (25.0, -40.0)
        _, target = forward_kinematics(*expected)
        result = inverse_kinematics(target)
        matched = [
            solution
            for solution in result.solutions
            if math.isclose(solution.shoulder_deg, expected[0], abs_tol=1e-7)
            and math.isclose(solution.elbow_deg, expected[1], abs_tol=1e-7)
        ]
        self.assertEqual(len(matched), 1)

    def test_joint_angles_use_observed_servo_directions(self):
        fake_pca_module = ModuleType("components.pca9685")
        fake_pca_module.PCA9685Servo = _RecordingServo
        board = SimpleNamespace(frequency=50)

        with patch.dict(sys.modules, {"components.pca9685": fake_pca_module}):
            arm = CupArm(board)
            arm.set_joint_angles(10.0, -20.0)
            arm.set_gripper_servo_position(90.0)

        self.assertAlmostEqual(
            arm.shoulder.angle, 10.0 * SERVO_COMMANDS_PER_JOINT_DEGREE
        )
        self.assertAlmostEqual(
            arm.elbow.angle, 20.0 * SERVO_COMMANDS_PER_JOINT_DEGREE
        )
        self.assertLessEqual(abs(arm.shoulder.angle), 90.0)
        self.assertLessEqual(abs(arm.elbow.angle), 90.0)
        self.assertEqual(arm.gripper.angle, 90.0)
        self.assertEqual(arm.gripper.options["min_angle"], -90.0)
        self.assertEqual(arm.gripper.options["max_angle"], 90.0)
        self.assertAlmostEqual(
            arm.gripper.options["min_pulse_us"], 833.333333, places=6
        )
        self.assertAlmostEqual(
            arm.gripper.options["max_pulse_us"], 2166.666667, places=6
        )


if __name__ == "__main__":
    unittest.main()
