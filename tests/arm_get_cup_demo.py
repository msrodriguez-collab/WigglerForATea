"""Generate a hardware-free right-pocket pickup and pull-out GIF."""

import math
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.patches import Circle


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.cup_arm import ArmGeometry, forward_kinematics, inverse_kinematics


def _interpolate_joint_segment(start, end, frame_count=24):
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


def _make_pickup_plan(geometry):
    cup = (18.0, 14.0)
    retreat = (15.0, 14.0)
    clearance = (12.0, 16.0)
    cup_solution = next(
        solution
        for solution in inverse_kinematics(cup, geometry).usable_solutions
        if solution.elbow_branch == -1
    )
    retreat_solution = next(
        solution
        for solution in inverse_kinematics(retreat, geometry).usable_solutions
        if solution.elbow_branch == -1
    )
    clearance_solution = next(
        solution
        for solution in inverse_kinematics(clearance, geometry).usable_solutions
        if solution.elbow_branch == -1
    )

    joint_waypoints = (
        (0.0, 0.0),
        (5.0, -5.0),
        (5.0, -60.0),
        (-34.0, -60.0),
        (cup_solution.shoulder_deg, cup_solution.elbow_deg),
        (retreat_solution.shoulder_deg, retreat_solution.elbow_deg),
        (clearance_solution.shoulder_deg, clearance_solution.elbow_deg),
    )
    poses = []
    for start, end in zip(joint_waypoints, joint_waypoints[1:]):
        poses.extend(_interpolate_joint_segment(start, end))
    poses.append(joint_waypoints[-1])
    return poses, cup, retreat, clearance


def main():
    geometry = ArmGeometry()
    poses, cup, retreat, clearance = _make_pickup_plan(geometry)
    poses.extend([poses[-1]] * 12)
    frames = []
    for shoulder, elbow in poses:
        elbow_position, hand_position = forward_kinematics(
            shoulder, elbow, geometry
        )
        result = inverse_kinematics(hand_position, geometry)
        if not any(
            solution.usable
            and math.isclose(solution.shoulder_deg, shoulder, abs_tol=1e-6)
            and math.isclose(solution.elbow_deg, elbow, abs_tol=1e-6)
            for solution in result.solutions
        ):
            raise RuntimeError(
                f"Unsafe pickup-path pose: shoulder={shoulder}, elbow={elbow}"
            )
        frames.append((shoulder, elbow, elbow_position, hand_position))

    figure, axes = plt.subplots(figsize=(8, 8))
    axes.set_title(
        "Right-pocket pickup: sweep below obstacle, enter, then pull out\n"
        "Simulation only — obstacle and wire clearances are estimates"
    )
    axes.axvspan(-5, geometry.minimum_hand_x_inches, color="tab:red", alpha=0.08)
    axes.axvline(
        geometry.minimum_hand_x_inches,
        color="tab:red",
        linestyle="--",
        label="Left table edge (hand stays right)",
    )
    if geometry.obstacle_center is not None:
        axes.add_patch(
            Circle(
                geometry.obstacle_center,
                geometry.obstacle_radius_inches,
                color="tab:red",
                alpha=0.35,
                label="Estimated obstacle",
            )
        )
    if geometry.upper_left_wire_center is not None:
        axes.add_patch(
            Circle(
                geometry.upper_left_wire_center,
                geometry.upper_left_wire_radius_inches,
                color="tab:purple",
                alpha=0.18,
                label="Estimated wire keepout",
            )
        )
    axes.plot(
        [frame[3][0] for frame in frames],
        [frame[3][1] for frame in frames],
        color="tab:green",
        linestyle=":",
        linewidth=2,
        label="Hand path",
    )
    axes.scatter(
        [cup[0]],
        [cup[1]],
        marker="s",
        s=100,
        color="tab:orange",
        label="Cup / pocket target",
    )
    axes.scatter(
        [retreat[0], clearance[0]],
        [retreat[1], clearance[1]],
        marker="x",
        s=65,
        color="tab:green",
        label="Pull-out and clear positions",
    )

    upper_line, = axes.plot([], [], color="tab:blue", linewidth=5, marker="o")
    forearm_line, = axes.plot([], [], color="tab:cyan", linewidth=5, marker="o")
    hand_point, = axes.plot([], [], marker="o", color="tab:purple", markersize=9)
    angle_label = axes.text(0.02, 0.02, "", transform=axes.transAxes, fontsize=9)

    axes.set_xlabel("X — right (inches)")
    axes.set_ylabel("Y — forward (inches)")
    axes.set_xlim(-9, 25)
    axes.set_ylim(-4, 27)
    axes.set_aspect("equal", adjustable="box")
    axes.grid(True, alpha=0.3)
    axes.legend(loc="upper right", fontsize=8)
    figure.tight_layout()

    def update(index):
        shoulder, elbow_angle, elbow, hand = frames[index]
        upper_line.set_data([0.0, elbow[0]], [0.0, elbow[1]])
        forearm_line.set_data([elbow[0], hand[0]], [elbow[1], hand[1]])
        hand_point.set_data([hand[0]], [hand[1]])
        angle_label.set_text(
            f"shoulder {shoulder:.1f}°   elbow {elbow_angle:.1f}°"
        )
        return upper_line, forearm_line, hand_point, angle_label

    animation = FuncAnimation(
        figure,
        update,
        frames=len(frames),
        interval=1000 / 12,
        blit=True,
    )
    output = Path(__file__).with_name("arm_get_cup.gif")
    animation.save(output, writer=PillowWriter(fps=12))
    plt.close(figure)
    print(f"Saved motion demo to {output}")


if __name__ == "__main__":
    main()
