"""Generate a hardware-free GIF of a small circular hand motion."""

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

from components.cup_arm import ArmGeometry, circular_path, solve_path


def main():
    geometry = ArmGeometry()
    center = (0.0, 22.5)
    radius = 1.0
    hand_path = circular_path(center, radius, point_count=48, clockwise=True)
    plan = solve_path(hand_path, geometry, preferred_elbow_branch=-1)

    figure, axes = plt.subplots(figsize=(7, 7))
    axes.set_title("Small clockwise circle test — simulation only")
    axes.add_patch(
        Circle(
            center,
            radius,
            fill=False,
            color="tab:green",
            linestyle=":",
            linewidth=2,
            label="Requested hand circle (1 in radius)",
        )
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
        [point[0] for point in hand_path],
        [point[1] for point in hand_path],
        color="tab:green",
        linestyle=":",
    )
    axes.scatter([center[0]], [center[1]], marker="+", color="tab:green")
    upper_line, = axes.plot([], [], color="tab:blue", linewidth=5, marker="o")
    forearm_line, = axes.plot([], [], color="tab:cyan", linewidth=5, marker="o")
    hand_point, = axes.plot([], [], marker="o", color="tab:purple", markersize=9)
    angle_label = axes.text(0.02, 0.02, "", transform=axes.transAxes, fontsize=9)

    axes.set_xlabel("X — right (inches)")
    axes.set_ylabel("Y — forward (inches)")
    axes.set_xlim(-9, 15)
    axes.set_ylim(-3, 27)
    axes.set_aspect("equal", adjustable="box")
    axes.grid(True, alpha=0.3)
    axes.legend(loc="upper right", fontsize=8)
    figure.tight_layout()

    def update(index):
        solution = plan[index]
        elbow = solution.elbow_position
        hand = solution.hand_position
        upper_line.set_data([0.0, elbow[0]], [0.0, elbow[1]])
        forearm_line.set_data([elbow[0], hand[0]], [elbow[1], hand[1]])
        hand_point.set_data([hand[0]], [hand[1]])
        angle_label.set_text(
            f"shoulder {solution.shoulder_deg:.1f}°   "
            f"elbow {solution.elbow_deg:.1f}°"
        )
        return upper_line, forearm_line, hand_point, angle_label

    animation = FuncAnimation(
        figure,
        update,
        frames=len(plan),
        interval=1000 / 12,
        blit=True,
    )
    output = Path(__file__).with_name("arm_circle_test.gif")
    animation.save(output, writer=PillowWriter(fps=12))
    plt.close(figure)
    print(f"Saved circle test to {output}")


if __name__ == "__main__":
    main()
