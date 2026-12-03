"""Reusable, IK-checked paths for simulated and physical arm tests."""

import math

from components.cup_arm import (
    forward_kinematics,
    inverse_kinematics,
    solve_path,
)


def interpolate_joint_segment(start, end, frame_count=24):
    frames = []
    for index in range(frame_count):
        fraction = index / frame_count
        eased = fraction * fraction * (3 - 2 * fraction)
        frames.append(
            (
                start[0] + (end[0] - start[0]) * eased,
                start[1] + (end[1] - start[1]) * eased,
            )
        )
    return frames


def interpolate_hand_segment(start, end, point_count):
    return tuple(
        (
            start[0] + (end[0] - start[0]) * index / point_count,
            start[1] + (end[1] - start[1]) * index / point_count,
        )
        for index in range(point_count + 1)
    )


def make_right_pocket_pickup_plan(geometry):
    cup = (18.0, 14.0)
    extended_pose = (-45.0, -10.0)
    cup_solution = next(
        solution
        for solution in inverse_kinematics(cup, geometry).usable_solutions
        if solution.elbow_branch == -1
    )
    _, extended_hand = forward_kinematics(*extended_pose, geometry)
    left_waypoint = (extended_hand[0] - 2.0, extended_hand[1])
    baseward_waypoint = (left_waypoint[0], left_waypoint[1] - 1.5)
    retract_points = interpolate_hand_segment(
        extended_hand, left_waypoint, point_count=20
    ) + interpolate_hand_segment(
        left_waypoint, baseward_waypoint, point_count=15
    )[1:]
    retract_plan = solve_path(
        retract_points, geometry, preferred_elbow_branch=-1
    )
    if not math.isclose(
        retract_plan[0].shoulder_deg, extended_pose[0], abs_tol=1e-6
    ) or not math.isclose(
        retract_plan[0].elbow_deg, extended_pose[1], abs_tol=1e-6
    ):
        raise ValueError("Pull-out path does not start at the extended pose")

    waypoints = (
        (0.0, 0.0),
        (5.0, -5.0),
        (5.0, -60.0),
        (-34.0, -60.0),
        (cup_solution.shoulder_deg, cup_solution.elbow_deg),
        extended_pose,
    )
    poses = []
    for start, end in zip(waypoints, waypoints[1:]):
        poses.extend(interpolate_joint_segment(start, end))
    poses.append(waypoints[-1])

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
    extended_index = next(
        index
        for index, pose in enumerate(poses)
        if math.isclose(pose[0], extended_pose[0], abs_tol=1e-6)
        and math.isclose(pose[1], extended_pose[1], abs_tol=1e-6)
    )
    return poses, cup, extended_pose, retract_points, cup_pose, extended_index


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
