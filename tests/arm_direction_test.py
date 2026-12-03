"""Generate a hardware-free GIF for checking joint-direction conventions."""

import math
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.cup_arm import (
    ArmGeometry,
    SERVO_COMMANDS_PER_JOINT_DEGREE,
    forward_kinematics,
)


def _interpolate_value(start, end, frame_count=12):
    values = []
    for index in range(frame_count):
        fraction = index / frame_count
        eased = fraction * fraction * (3 - 2 * fraction)
        values.append(start + (end - start) * eased)
    return values


def _build_frames():
    baseline_shoulder = -12.0
    baseline_elbow = -12.0
    frames = []

    for value in _interpolate_value(baseline_shoulder, -16.0):
        frames.append(
            (
                value,
                baseline_elbow,
                0.0,
                "Shoulder CW — longer pulse",
            )
        )
    for value in _interpolate_value(-16.0, -8.0):
        frames.append(
            (
                value,
                baseline_elbow,
                0.0,
                "Shoulder CCW — shorter pulse",
            )
        )
    for value in _interpolate_value(-8.0, baseline_shoulder):
        frames.append((value, baseline_elbow, 0.0, "Shoulder returns to center"))

    for value in _interpolate_value(baseline_elbow, -16.0):
        frames.append(
            (
                baseline_shoulder,
                value,
                0.0,
                "Elbow CW — shorter pulse",
            )
        )
    for value in _interpolate_value(-16.0, -8.0):
        frames.append(
            (
                baseline_shoulder,
                value,
                0.0,
                "Elbow CCW — longer pulse",
            )
        )
    for value in _interpolate_value(-8.0, baseline_elbow):
        frames.append((baseline_shoulder, value, 0.0, "Elbow returns to center"))

    for value in _interpolate_value(0.0, 8.0):
        frames.append(
            (
                baseline_shoulder,
                baseline_elbow,
                value,
                "Gripper CW — longer pulse",
            )
        )
    for value in _interpolate_value(8.0, -8.0):
        frames.append(
            (
                baseline_shoulder,
                baseline_elbow,
                value,
                "Gripper CCW — shorter pulse",
            )
        )
    for value in _interpolate_value(-8.0, 0.0):
        frames.append(
            (baseline_shoulder, baseline_elbow, value, "Gripper returns to center")
        )
    return frames


def main():
    geometry = ArmGeometry()
    frames = _build_frames()
    figure, axes = plt.subplots(figsize=(8, 8))
    axes.set_title(
        "Direction check: shoulder → elbow → gripper\n"
        "Simulation only — verify actual servo movement at low power"
    )
    if geometry.obstacle_center is not None:
        from matplotlib.patches import Circle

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
        from matplotlib.patches import Circle

        axes.add_patch(
            Circle(
                geometry.upper_left_wire_center,
                geometry.upper_left_wire_radius_inches,
                color="tab:purple",
                alpha=0.18,
                label="Estimated wire keepout",
            )
        )

    upper_line, = axes.plot([], [], color="tab:blue", linewidth=5, marker="o")
    forearm_line, = axes.plot([], [], color="tab:cyan", linewidth=5, marker="o")
    hand_point, = axes.plot([], [], marker="o", color="tab:purple", markersize=9)
    gripper_horn, = axes.plot([], [], color="tab:orange", linewidth=3, marker="o")
    step_label = axes.text(0.02, 0.96, "", transform=axes.transAxes, fontsize=11)
    angle_label = axes.text(0.02, 0.02, "", transform=axes.transAxes, fontsize=9)

    axes.set_xlabel("X — right (inches)")
    axes.set_ylabel("Y — forward (inches)")
    axes.set_xlim(-9, 17)
    axes.set_ylim(-3, 27)
    axes.set_aspect("equal", adjustable="box")
    axes.grid(True, alpha=0.3)
    axes.legend(loc="upper right", fontsize=8)
    figure.tight_layout()

    def update(index):
        shoulder, elbow_angle, gripper_angle, label = frames[index]
        elbow, hand = forward_kinematics(shoulder, elbow_angle, geometry)
        upper_line.set_data([0.0, elbow[0]], [0.0, elbow[1]])
        forearm_line.set_data([elbow[0], hand[0]], [elbow[1], hand[1]])
        hand_point.set_data([hand[0]], [hand[1]])
        gripper_physical_angle = (
            gripper_angle / SERVO_COMMANDS_PER_JOINT_DEGREE
        )
        horn_radians = math.radians(gripper_physical_angle)
        horn_x = hand[0] + 1.5 * math.sin(horn_radians)
        horn_y = hand[1] + 1.5 * math.cos(horn_radians)
        gripper_horn.set_data([hand[0], horn_x], [hand[1], horn_y])
        step_label.set_text(label)
        step_label.set_color("tab:green")
        angle_label.set_text(
            f"geometric S {shoulder:.1f}° / E {elbow_angle:.1f}°   "
            "PCA commands "
            f"S {shoulder * SERVO_COMMANDS_PER_JOINT_DEGREE:.1f}° / "
            f"E {-elbow_angle * SERVO_COMMANDS_PER_JOINT_DEGREE:.1f}° / "
            f"G command {gripper_angle:.1f}° / "
            f"physical {gripper_physical_angle:.1f}°"
        )
        return (
            upper_line,
            forearm_line,
            hand_point,
            gripper_horn,
            step_label,
            angle_label,
        )

    animation = FuncAnimation(
        figure,
        update,
        frames=len(frames),
        interval=1000 / 12,
        blit=True,
    )
    output = Path(__file__).with_name("arm_direction_test.gif")
    animation.save(output, writer=PillowWriter(fps=12))
    plt.close(figure)
    print(f"Saved direction test to {output}")


if __name__ == "__main__":
    main()
