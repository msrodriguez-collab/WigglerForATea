"""Reusable, IK-checked paths for simulated and physical arm tests."""

from dataclasses import replace
import math

from components.cup_arm import (
    forward_kinematics,
    inverse_kinematics,
    solve_path,
)


def interpolate_hand_segment(start, end, point_count):
    return tuple(
        (
            start[0] + (end[0] - start[0]) * index / point_count,
            start[1] + (end[1] - start[1]) * index / point_count,
        )
        for index in range(point_count + 1)
    )


def make_right_pocket_pickup_plan(geometry):
    cup = (17.25, 12.0)
    post_pickup_left_waypoint = (cup[0] - 5.0, cup[1])
    release_hand = (0.0, 21.0)
    left_waypoint = (-3.0, 21.0)
    wire_clearance_waypoint = (-3.0, 17.0)
    far_left_waypoint = (-6.0, 17.0)
    clearance_waypoint = (-4.0, 16.0)
    pullback_target = (0.0, 14.0)
    retract_geometry = replace(
        geometry,
        minimum_hand_x_inches=min(
            geometry.minimum_hand_x_inches,
            wire_clearance_waypoint[0],
            far_left_waypoint[0],
            clearance_waypoint[0],
        ),
    )
    cup_solution = next(
        solution
        for solution in inverse_kinematics(cup, geometry).usable_solutions
        if solution.elbow_branch == -1
    )
    carry_points = (
        interpolate_hand_segment(cup, post_pickup_left_waypoint, point_count=10)
        + interpolate_hand_segment(
            post_pickup_left_waypoint, release_hand, point_count=100
        )[1:]
    )
    carry_plan = solve_path(
        carry_points, geometry, preferred_elbow_branch=-1
    )
    if not math.isclose(
        carry_plan[0].shoulder_deg, cup_solution.shoulder_deg, abs_tol=1e-6
    ) or not math.isclose(
        carry_plan[0].elbow_deg, cup_solution.elbow_deg, abs_tol=1e-6
    ):
        raise ValueError("Carry path does not start at the cup pose")

    approach_points = (
        interpolate_hand_segment(
            pullback_target, (0.0, 15.0), point_count=5
        )
        + interpolate_hand_segment((0.0, 15.0), (18.0, 15.0), point_count=96)[1:]
        + interpolate_hand_segment((18.0, 15.0), cup, point_count=12)[1:]
    )
    approach_plan = solve_path(
        approach_points, geometry, preferred_elbow_branch=-1
    )
    if not math.isclose(
        approach_plan[-1].shoulder_deg, cup_solution.shoulder_deg, abs_tol=1e-6
    ) or not math.isclose(
        approach_plan[-1].elbow_deg, cup_solution.elbow_deg, abs_tol=1e-6
    ):
        raise ValueError("Approach path does not end at the cup pose")

    retract_points = interpolate_hand_segment(
        release_hand, left_waypoint, point_count=10
    ) + interpolate_hand_segment(
        left_waypoint, wire_clearance_waypoint, point_count=20
    )[1:] + interpolate_hand_segment(
        wire_clearance_waypoint, far_left_waypoint, point_count=15
    )[1:] + interpolate_hand_segment(
        far_left_waypoint, clearance_waypoint, point_count=10
    )[1:] + interpolate_hand_segment(
        clearance_waypoint, pullback_target, point_count=60
    )[1:]
    retract_plan = solve_path(
        retract_points, retract_geometry, preferred_elbow_branch=-1
    )
    release_pose = (
        carry_plan[-1].shoulder_deg,
        carry_plan[-1].elbow_deg,
    )
    if not math.isclose(
        retract_plan[0].shoulder_deg, release_pose[0], abs_tol=1e-6
    ) or not math.isclose(
        retract_plan[0].elbow_deg, release_pose[1], abs_tol=1e-6
    ):
        raise ValueError("Retract path does not start at the release pose")
    if not math.isclose(
        approach_plan[0].shoulder_deg, retract_plan[-1].shoulder_deg, abs_tol=1e-6
    ) or not math.isclose(
        approach_plan[0].elbow_deg, retract_plan[-1].elbow_deg, abs_tol=1e-6
    ):
        raise ValueError("Approach and retract paths must share their endpoint")

    poses = [
        (solution.shoulder_deg, solution.elbow_deg)
        for solution in approach_plan
    ]
    poses.extend(
        (solution.shoulder_deg, solution.elbow_deg)
        for solution in carry_plan[1:]
    )

    for shoulder, elbow in poses:
        _, hand = forward_kinematics(shoulder, elbow, geometry)
        result = inverse_kinematics(hand, geometry)
        if not any(
            solution.usable
            and math.isclose(solution.shoulder_deg, shoulder, abs_tol=1e-6)
            and math.isclose(solution.elbow_deg, elbow, abs_tol=1e-6)
            for solution in result.solutions
        ):
            raise ValueError(
                f"Unsafe pickup-path pose: shoulder={shoulder}, elbow={elbow}"
            )

    cup_pose = (cup_solution.shoulder_deg, cup_solution.elbow_deg)
    release_index = len(poses) - 1
    return (
        poses,
        cup,
        release_pose,
        retract_points,
        cup_pose,
        release_index,
        retract_geometry,
    )


def make_base_inward_path(geometry, point_count=31):
    if point_count < 2:
        raise ValueError("point_count must be at least 2")
    start_radius = geometry.upper_link_inches + geometry.forearm_inches
    end_radius = start_radius * 0.9
    if end_radius <= abs(geometry.upper_link_inches - geometry.forearm_inches):
        raise ValueError("The inward path ends inside the reachable workspace")

    points = tuple(
        (
            0.0,
            start_radius + (end_radius - start_radius) * index / (point_count - 1),
        )
        for index in range(point_count)
    )
    solve_path(points, geometry, preferred_elbow_branch=-1)
    return points
