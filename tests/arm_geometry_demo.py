"""Draw the configurable keepouts and reference pose for the cup arm."""

from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Circle


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.cup_arm import ArmGeometry, forward_kinematics


def main():
    geometry = ArmGeometry()
    elbow, hand = forward_kinematics(0, 0, geometry)
    figure, axes = plt.subplots(figsize=(8, 8))
    figure.suptitle("Cup arm — approximate top-down reference")

    axes.axvspan(
        -9,
        geometry.minimum_hand_x_inches,
        color="tab:red",
        alpha=0.08,
    )
    axes.axvline(
        geometry.minimum_hand_x_inches,
        color="tab:red",
        linestyle="--",
        label="Cup-held path stays right of X=-2 in",
    )

    shoulder = (0, 0)
    axes.plot(
        [shoulder[0], elbow[0], hand[0]],
        [shoulder[1], elbow[1], hand[1]],
        color="tab:blue",
        marker="o",
        linewidth=5,
        markersize=9,
        label="Straight arm (both servos at 0°)",
    )
    axes.annotate("Shoulder", shoulder, xytext=(8, -16), textcoords="offset points")
    axes.annotate("Elbow", elbow, xytext=(8, 0), textcoords="offset points")
    axes.annotate("Hand / gripper", hand, xytext=(8, 0), textcoords="offset points")
    axes.text(
        0.5,
        6,
        f"about {geometry.upper_link_inches:g} in",
        color="tab:blue",
    )
    axes.text(
        0.5,
        18,
        f"about {geometry.forearm_inches:g} in",
        color="tab:blue",
    )

    if geometry.obstacle_center is not None:
        axes.add_patch(
            Circle(
                geometry.obstacle_center,
                geometry.obstacle_radius_inches,
                color="tab:red",
                alpha=0.35,
                label=(
                    "Estimated obstacle near "
                    f"{geometry.obstacle_center[0]:g}, "
                    f"{geometry.obstacle_center[1]:g}"
                ),
            )
        )
    if geometry.upper_left_wire_center is not None:
        axes.add_patch(
            Circle(
                geometry.upper_left_wire_center,
                geometry.upper_left_wire_radius_inches,
                color="tab:purple",
                alpha=0.18,
                label="Estimated upper-left wire keepout",
            )
        )

    axes.set_xlabel("X — right (inches)")
    axes.set_ylabel("Y — forward (inches)")
    axes.set_xlim(-9, 25)
    axes.set_ylim(-4, 27)
    axes.set_aspect("equal", adjustable="box")
    axes.grid(True, alpha=0.3)
    axes.legend(loc="upper right", fontsize=8)
    figure.text(
        0.13,
        0.025,
        "Obstacle size and wire keepout are adjustable estimates, not measured boundaries.",
        fontsize=8,
    )
    figure.tight_layout(rect=(0, 0.05, 1, 1))

    output = Path(__file__).with_name("arm_geometry_demo.png")
    figure.savefig(output, dpi=160)
    plt.close(figure)
    print(f"Saved geometry demo to {output}")


if __name__ == "__main__":
    main()
