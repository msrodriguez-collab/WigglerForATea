"""Generate a hardware-free right-pocket pickup and pull-out GIF."""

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

from components.cup_arm import ArmGeometry, forward_kinematics, solve_path
from components.arm_path_plans import make_right_pocket_pickup_plan


ANIMATION_FPS = 18
GRIPPER_OPEN_ANGLE_DEG = -90.0
GRIPPER_CLOSED_ANGLE_DEG = 0.0


def _gripper_transition_frames(pose, start_angle, end_angle, state, frame_count=6):
    return [
        (
            pose[0],
            pose[1],
            start_angle + (end_angle - start_angle) * index / frame_count,
            state,
        )
        for index in range(1, frame_count + 1)
    ]


def main():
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
    _, release_hand = forward_kinematics(*release_pose, geometry)
    retract_plan = solve_path(
        retract_points, retract_geometry, preferred_elbow_branch=-1
    )
    contracted_hand = retract_points[-1]
    cup_index = poses.index(cup_pose)
    frames = []
    for index, (shoulder, elbow) in enumerate(poses):
        if index < cup_index:
            frames.append(
                (shoulder, elbow, GRIPPER_OPEN_ANGLE_DEG, "open")
            )
        elif index == cup_index:
            pose = (shoulder, elbow)
            frames.append((*pose, GRIPPER_OPEN_ANGLE_DEG, "open"))
            frames.extend(
                _gripper_transition_frames(
                    pose,
                    GRIPPER_OPEN_ANGLE_DEG,
                    GRIPPER_CLOSED_ANGLE_DEG,
                    "closing",
                )
            )
        elif index < release_index:
            frames.append(
                (shoulder, elbow, GRIPPER_CLOSED_ANGLE_DEG, "closed")
            )
        else:
            pose = (shoulder, elbow)
            frames.append((*pose, GRIPPER_CLOSED_ANGLE_DEG, "closed"))
            frames.extend(
                _gripper_transition_frames(
                    pose,
                    GRIPPER_CLOSED_ANGLE_DEG,
                    GRIPPER_OPEN_ANGLE_DEG,
                    "opening",
                )
            )

    retract_midpoint = len(retract_plan) // 2
    for index, solution in enumerate(retract_plan[1:], start=1):
        pose = (solution.shoulder_deg, solution.elbow_deg)
        if index < retract_midpoint:
            frames.append((*pose, GRIPPER_OPEN_ANGLE_DEG, "open"))
        elif index == retract_midpoint:
            frames.append((*pose, GRIPPER_OPEN_ANGLE_DEG, "open"))
            frames.extend(
                _gripper_transition_frames(
                    pose,
                    GRIPPER_OPEN_ANGLE_DEG,
                    GRIPPER_CLOSED_ANGLE_DEG,
                    "closing",
                )
            )
        else:
            frames.append((*pose, GRIPPER_CLOSED_ANGLE_DEG, "closed"))
    frames.extend([(*frames[-1][:2], GRIPPER_CLOSED_ANGLE_DEG, "closed")] * 12)

    articulated_frames = []
    for shoulder, elbow, gripper_angle, gripper_state in frames:
        elbow_position, hand_position = forward_kinematics(
            shoulder, elbow, geometry
        )
        articulated_frames.append(
            (
                shoulder,
                elbow,
                gripper_angle,
                gripper_state,
                elbow_position,
                hand_position,
            )
        )

    figure, axes = plt.subplots(figsize=(8, 8))
    axes.set_title(
        "Right-pocket pickup: carry around guard, release near straight, "
        "then retract\n"
        "Simulation only — obstacle and wire clearances are estimates"
    )
    axes.axvspan(-5, geometry.minimum_hand_x_inches, color="tab:red", alpha=0.08)
    axes.axvline(
        geometry.minimum_hand_x_inches,
        color="tab:red",
        linestyle="--",
        label="Left table edge (cup-held path limit)",
    )
    if geometry.obstacle_center is not None:
        axes.add_patch(
            Circle(
                geometry.obstacle_center,
                geometry.obstacle_radius_inches,
                color="tab:red",
                alpha=0.35,
                label="Estimated 3-inch guard",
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
        [release_hand[0], contracted_hand[0]],
        [release_hand[1], contracted_hand[1]],
        marker="x",
        s=65,
        color="tab:green",
        label="Release and final retract positions",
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
        (
            shoulder,
            elbow_angle,
            gripper_angle,
            gripper_state,
            elbow,
            hand,
        ) = articulated_frames[index]
        upper_line.set_data([0.0, elbow[0]], [0.0, elbow[1]])
        forearm_line.set_data([elbow[0], hand[0]], [elbow[1], hand[1]])
        hand_point.set_data([hand[0]], [hand[1]])
        angle_label.set_text(
            f"shoulder {shoulder:.1f}°   elbow {elbow_angle:.1f}°   "
            f"gripper {gripper_state} ({gripper_angle:.0f}°)"
        )
        return upper_line, forearm_line, hand_point, angle_label

    animation = FuncAnimation(
        figure,
        update,
        frames=len(articulated_frames),
        interval=1000 / ANIMATION_FPS,
        blit=True,
    )
    output = Path(__file__).with_name("arm_get_cup.gif")
    animation.save(output, writer=PillowWriter(fps=ANIMATION_FPS))
    plt.close(figure)
    print(f"Saved motion demo to {output}")


if __name__ == "__main__":
    main()
