"""Planar cup-arm kinematics and PCA9685 control.

Coordinates are viewed from above: the shoulder is (0, 0), +Y is forward,
and +X is right. Geometric joint angles are relative to the straight pose;
counterclockwise is positive and clockwise is negative. At (0, 0), both links
are straight and point along +Y.

Link lengths default to rough 12-inch estimates. The hand must remain right
of X=-2 inches, while the elbow may cross that edge and is kept left of the
hand. A small circular obstacle is approximated at (10, 20) inches, with a
configurable radius. A separate configurable upper-left keepout approximates
wire stiffness; neither shape is a measured physical boundary.

The default servo calibration uses the observed shoulder and elbow zero
offsets and approximate angle ratios. It converts angles without imposing
limits; the arm's normal kinematics separately enforce mechanical joint limits.
"""

from dataclasses import dataclass
import math
import time
from typing import Optional, Sequence, Tuple

from components.project_config import load_project_config, load_servo_config


Point = Tuple[float, float]
JointLimits = Tuple[Tuple[float, float], Tuple[float, float]]


@dataclass(frozen=True)
class ServoAngleCalibration:
    """Map geometric degrees to servo-command degrees without angle bounds."""

    command_at_zero_deg: float
    command_degrees_per_joint_degree: float

    def to_servo_command(self, joint_angle_deg: float) -> float:
        _require_finite(joint_angle_deg, "joint angle")
        return (
            self.command_at_zero_deg
            + self.command_degrees_per_joint_degree * joint_angle_deg
        )


@dataclass(frozen=True)
class ArmCalibrationProfile:
    shoulder: ServoAngleCalibration
    elbow: ServoAngleCalibration
    gripper: ServoAngleCalibration


@dataclass(frozen=True)
class ArmGeometry:
    upper_link_inches: float = 12.0
    forearm_inches: float = 12.0
    minimum_hand_x_inches: float = -2.0
    obstacle_center: Optional[Point] = (10.0, 20.0)
    obstacle_radius_inches: float = 1.5
    upper_left_wire_center: Optional[Point] = (-7.0, 20.0)
    upper_left_wire_radius_inches: float = 2.0

    def __post_init__(self):
        values = (
            self.upper_link_inches,
            self.forearm_inches,
            self.minimum_hand_x_inches,
            self.obstacle_radius_inches,
            self.upper_left_wire_radius_inches,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Arm geometry values must be finite")
        if self.upper_link_inches <= 0 or self.forearm_inches <= 0:
            raise ValueError("Arm link lengths must be positive")
        if self.obstacle_radius_inches < 0:
            raise ValueError("Obstacle radius must not be negative")
        if self.upper_left_wire_radius_inches < 0:
            raise ValueError("Wire keepout radius must not be negative")
        for center, name in (
            (self.obstacle_center, "obstacle center"),
            (self.upper_left_wire_center, "upper-left wire center"),
        ):
            if center is not None and (
                len(center) != 2 or not all(math.isfinite(value) for value in center)
            ):
                raise ValueError(f"{name} must contain two finite coordinates")


DEFAULT_GEOMETRY = ArmGeometry()
DEFAULT_JOINT_LIMITS: JointLimits = ((-110.0, 110.0), (-110.0, 110.0))
DEFAULT_GRIPPER_ANGLE_LIMITS = (-90.0, 0.0)
DEFAULT_CALIBRATION_PROFILE = ArmCalibrationProfile(
    shoulder=ServoAngleCalibration(
        command_at_zero_deg=-20.0,
        command_degrees_per_joint_degree=60.0 / 45.0,
    ),
    elbow=ServoAngleCalibration(
        command_at_zero_deg=5.0,
        command_degrees_per_joint_degree=-75.0 / 45.0,
    ),
    gripper=ServoAngleCalibration(
        command_at_zero_deg=20.0,
        command_degrees_per_joint_degree=11.0 / 9.0,
    ),
)


def _load_arm_calibration() -> ArmCalibrationProfile:
    corrections = load_project_config().get("arm_corrections")
    if not isinstance(corrections, dict):
        raise ValueError("Project config must contain an 'arm_corrections' object")

    def load_joint_correction(joint: str) -> ServoAngleCalibration:
        correction = corrections.get(joint)
        if not isinstance(correction, dict):
            raise ValueError(f"Arm correction for '{joint}' must be an object")
        calibration = ServoAngleCalibration(
            command_at_zero_deg=correction["command_at_zero_deg"],
            command_degrees_per_joint_degree=correction[
                "command_degrees_per_joint_degree"
            ],
        )
        _require_finite(calibration.command_at_zero_deg, f"{joint} zero correction")
        _require_finite(
            calibration.command_degrees_per_joint_degree,
            f"{joint} angle correction",
        )
        return calibration

    return ArmCalibrationProfile(
        shoulder=load_joint_correction("shoulder"),
        elbow=load_joint_correction("elbow"),
        gripper=load_joint_correction("gripper"),
    )


@dataclass(frozen=True)
class IKSolution:
    shoulder_deg: float
    elbow_deg: float
    elbow_position: Point
    hand_position: Point
    elbow_branch: int
    rejection_reasons: Tuple[str, ...] = ()

    @property
    def usable(self) -> bool:
        return not self.rejection_reasons


@dataclass(frozen=True)
class IKResult:
    target: Point
    solutions: Tuple[IKSolution, ...]
    infinitely_many_solutions: bool = False

    @property
    def mathematical_solution_count(self):
        if self.infinitely_many_solutions:
            return math.inf
        return len(self.solutions)

    @property
    def usable_solutions(self) -> Tuple[IKSolution, ...]:
        return tuple(solution for solution in self.solutions if solution.usable)


def forward_kinematics(
    shoulder_deg: float,
    elbow_deg: float,
    geometry: ArmGeometry = DEFAULT_GEOMETRY,
) -> Tuple[Point, Point]:
    """Return elbow and hand XY positions for geometric joint angles."""
    _require_finite(shoulder_deg, "shoulder angle")
    _require_finite(elbow_deg, "elbow angle")

    shoulder = math.radians(shoulder_deg)
    elbow = math.radians(elbow_deg)
    elbow_position = (
        -geometry.upper_link_inches * math.sin(shoulder),
        geometry.upper_link_inches * math.cos(shoulder),
    )
    hand_heading = shoulder + elbow
    hand_position = (
        elbow_position[0] - geometry.forearm_inches * math.sin(hand_heading),
        elbow_position[1] + geometry.forearm_inches * math.cos(hand_heading),
    )
    return elbow_position, hand_position


def inverse_kinematics(
    target: Point,
    geometry: ArmGeometry = DEFAULT_GEOMETRY,
    joint_limits: JointLimits = DEFAULT_JOINT_LIMITS,
) -> IKResult:
    """Return both mathematical IK branches and mark branches violating limits.

    Geometric angles are positive counterclockwise from the straight-ahead
    direction. A typical reachable target has two solutions: elbow branches
    with positive and negative relative elbow angles. The robot's joint limits,
    left table edge, and simplified right-side obstacle mark unusable branches.
    """
    if len(target) != 2:
        raise ValueError("target must contain X and Y coordinates")
    x, y = target
    _require_finite(x, "target X")
    _require_finite(y, "target Y")
    _validate_joint_limits(joint_limits)

    upper = geometry.upper_link_inches
    forearm = geometry.forearm_inches
    distance = math.hypot(x, y)
    tolerance = 1e-9
    if distance > upper + forearm + tolerance:
        return IKResult((x, y), ())
    if distance < abs(upper - forearm) - tolerance:
        return IKResult((x, y), ())
    if distance <= tolerance and math.isclose(upper, forearm, abs_tol=tolerance):
        return IKResult((x, y), (), infinitely_many_solutions=True)

    cosine_elbow = (
        distance * distance - upper * upper - forearm * forearm
    ) / (2 * upper * forearm)
    cosine_elbow = max(-1.0, min(1.0, cosine_elbow))
    elbow_magnitude = math.acos(cosine_elbow)

    candidates = []
    for branch in (1, -1):
        elbow_angle = branch * elbow_magnitude
        shoulder_heading = math.atan2(y, x) - math.atan2(
            forearm * math.sin(elbow_angle),
            upper + forearm * math.cos(elbow_angle),
        )
        shoulder_angle = _normalize_degrees(
            math.degrees(shoulder_heading) - 90.0
        )
        elbow_deg = math.degrees(elbow_angle)
        elbow_position, hand_position = forward_kinematics(
            shoulder_angle, elbow_deg, geometry
        )
        reasons = _rejection_reasons(
            shoulder_angle,
            elbow_deg,
            elbow_position,
            hand_position,
            geometry,
            joint_limits,
        )
        candidate = IKSolution(
            shoulder_deg=shoulder_angle,
            elbow_deg=elbow_deg,
            elbow_position=elbow_position,
            hand_position=hand_position,
            elbow_branch=branch,
            rejection_reasons=reasons,
        )
        if not any(_same_configuration(candidate, old) for old in candidates):
            candidates.append(candidate)

    return IKResult((x, y), tuple(candidates))


def parabolic_path(
    start: Point,
    target: Point,
    point_count: int = 60,
    upward_bow_inches: float = 2.0,
) -> Tuple[Point, ...]:
    """Create a quadratic arc that bows toward +Y between two hand positions."""
    if point_count < 2:
        raise ValueError("point_count must be at least 2")
    for value, name in (
        (start[0], "start X"),
        (start[1], "start Y"),
        (target[0], "target X"),
        (target[1], "target Y"),
        (upward_bow_inches, "upward bow"),
    ):
        _require_finite(value, name)

    points = []
    for index in range(point_count):
        fraction = index / (point_count - 1)
        x = start[0] + (target[0] - start[0]) * fraction
        y = (
            start[1]
            + (target[1] - start[1]) * fraction
            + 4 * upward_bow_inches * fraction * (1 - fraction)
        )
        points.append((x, y))
    return tuple(points)


def circular_path(
    center: Point,
    radius_inches: float = 1.0,
    point_count: int = 48,
    clockwise: bool = True,
) -> Tuple[Point, ...]:
    """Create a small closed XY circle, clockwise by default."""
    if point_count < 3:
        raise ValueError("point_count must be at least 3")
    if radius_inches <= 0 or not math.isfinite(radius_inches):
        raise ValueError("radius_inches must be finite and positive")
    _require_finite(center[0], "circle center X")
    _require_finite(center[1], "circle center Y")
    direction = -1 if clockwise else 1
    return tuple(
        (
            center[0] + radius_inches * math.cos(direction * 2 * math.pi * index / point_count),
            center[1] + radius_inches * math.sin(direction * 2 * math.pi * index / point_count),
        )
        for index in range(point_count + 1)
    )


def solve_path(
    points: Sequence[Point],
    geometry: ArmGeometry = DEFAULT_GEOMETRY,
    joint_limits: JointLimits = DEFAULT_JOINT_LIMITS,
    preferred_elbow_branch: int = -1,
) -> Tuple[IKSolution, ...]:
    """Choose a continuous usable IK branch for each sampled hand position."""
    if preferred_elbow_branch not in (-1, 1):
        raise ValueError("preferred_elbow_branch must be -1 or 1")

    chosen = []
    previous = None
    for index, point in enumerate(points):
        result = inverse_kinematics(point, geometry, joint_limits)
        options = result.usable_solutions
        if not options:
            raise ValueError(
                f"Path point {index} at {point} has no usable IK solution"
            )

        if previous is None:
            solution = min(
                options,
                key=lambda option: (
                    option.elbow_branch != preferred_elbow_branch,
                    abs(option.shoulder_deg) + abs(option.elbow_deg),
                ),
            )
        else:
            solution = min(
                options,
                key=lambda option: (
                    abs(option.shoulder_deg - previous.shoulder_deg)
                    + abs(option.elbow_deg - previous.elbow_deg),
                    option.elbow_branch != preferred_elbow_branch,
                ),
            )
        chosen.append(solution)
        previous = solution
    return tuple(chosen)


class CupArm:
    """Control a two-link planar arm and its independent gripper servo.

    The given PCA9685 remains caller-owned; cleanup stops this arm's channels
    but does not deinitialize a PCA board that may be shared by other devices.
    """

    def __init__(
        self,
        pca,
        shoulder_channel: int = 1,
        elbow_channel: int = 2,
        gripper_channel: int = 3,
        geometry: ArmGeometry = DEFAULT_GEOMETRY,
        joint_limits: JointLimits = DEFAULT_JOINT_LIMITS,
        calibration: Optional[ArmCalibrationProfile] = None,
        servo_angle_limit_deg: Optional[float] = None,
        min_pulse_us: Optional[float] = None,
        max_pulse_us: Optional[float] = None,
    ):
        if pca.frequency != 50:
            raise ValueError("CupArm servos require a PCA9685 frequency of 50 Hz")
        channels = (shoulder_channel, elbow_channel, gripper_channel)
        if any(not 0 <= channel < 16 for channel in channels):
            raise ValueError("PCA9685 channel must be between 0 and 15")
        if len(set(channels)) != len(channels):
            raise ValueError("CupArm servos must use distinct PCA9685 channels")
        _validate_joint_limits(joint_limits)

        from components.pca9685 import PCA9685Servo

        self.pca = pca
        self.geometry = geometry
        self.joint_limits = joint_limits
        self.calibration = (
            _load_arm_calibration()
            if calibration is None
            else calibration
        )
        self.shoulder_channel = shoulder_channel
        self.elbow_channel = elbow_channel
        self.gripper_channel = gripper_channel
        servo_options = load_servo_config("arm_joint")
        if servo_angle_limit_deg is not None:
            _require_finite(servo_angle_limit_deg, "servo angle limit")
            if servo_angle_limit_deg <= 0:
                raise ValueError("servo_angle_limit_deg must be positive")
            servo_options["min_angle"] = -servo_angle_limit_deg
            servo_options["max_angle"] = servo_angle_limit_deg
        if min_pulse_us is not None:
            servo_options["min_pulse_us"] = min_pulse_us
        if max_pulse_us is not None:
            servo_options["max_pulse_us"] = max_pulse_us
        _require_finite(servo_options["min_angle"], "minimum servo angle")
        _require_finite(servo_options["max_angle"], "maximum servo angle")
        _require_finite(servo_options["min_pulse_us"], "minimum pulse width")
        _require_finite(servo_options["max_pulse_us"], "maximum pulse width")
        if servo_options["min_angle"] >= servo_options["max_angle"]:
            raise ValueError("Servo angle limits must be increasing")
        if (
            servo_options["min_pulse_us"] <= 0
            or servo_options["min_pulse_us"] >= servo_options["max_pulse_us"]
        ):
            raise ValueError("Pulse widths must be positive and increasing")
        self.shoulder = PCA9685Servo(pca, shoulder_channel, **servo_options)
        self.elbow = PCA9685Servo(pca, elbow_channel, **servo_options)
        self.gripper = PCA9685Servo(pca, gripper_channel, **servo_options)
        self.current_joint_angles: Optional[Tuple[float, float]] = None

    def solve(self, target: Point) -> IKResult:
        return inverse_kinematics(target, self.geometry, self.joint_limits)

    def set_joint_angles(
        self,
        shoulder_deg: float,
        elbow_deg: float,
        *,
        geometry: Optional[ArmGeometry] = None,
    ) -> None:
        motion_geometry = self.geometry if geometry is None else geometry
        _validate_requested_angles(
            shoulder_deg, elbow_deg, motion_geometry, self.joint_limits
        )
        self._command_calibrated_angle("shoulder", shoulder_deg)
        self._command_calibrated_angle("elbow", elbow_deg)
        self.current_joint_angles = (shoulder_deg, elbow_deg)

    def move_to(
        self,
        target: Point,
        elbow_branch: Optional[int] = None,
    ) -> IKSolution:
        result = self.solve(target)
        options = result.usable_solutions
        if elbow_branch is not None:
            if elbow_branch not in (-1, 1):
                raise ValueError("elbow_branch must be -1 or 1")
            options = tuple(
                option for option in options if option.elbow_branch == elbow_branch
            )
        if not options:
            raise ValueError(
                f"Target {target} has no usable solution for the requested branch"
            )
        if len(options) > 1:
            if self.current_joint_angles is None:
                raise ValueError(
                    f"Target {target} has multiple usable solutions; "
                    "select elbow_branch=-1 or 1"
                )
            current_shoulder, current_elbow = self.current_joint_angles
            solution = min(
                options,
                key=lambda option: (
                    abs(option.shoulder_deg - current_shoulder)
                    + abs(option.elbow_deg - current_elbow)
                ),
            )
        else:
            solution = options[0]
        self.set_joint_angles(solution.shoulder_deg, solution.elbow_deg)
        return solution

    def move_along_path(
        self,
        points: Sequence[Point],
        delay_s: float = 1.0 / 30.0,
        preferred_elbow_branch: int = -1,
        *,
        geometry: Optional[ArmGeometry] = None,
    ) -> Tuple[IKSolution, ...]:
        if not math.isfinite(delay_s) or delay_s < 0:
            raise ValueError("delay_s must be finite and nonnegative")
        path_geometry = self.geometry if geometry is None else geometry
        plan = solve_path(
            points,
            path_geometry,
            self.joint_limits,
            preferred_elbow_branch,
        )
        for solution in plan:
            self.set_joint_angles(
                solution.shoulder_deg,
                solution.elbow_deg,
                geometry=path_geometry,
            )
            if delay_s:
                time.sleep(delay_s)
        return plan

    def set_gripper_angle(self, angle_deg: float) -> None:
        """Set the gripper angle; -90 degrees is open and zero is closed."""
        _require_finite(angle_deg, "gripper angle")
        minimum, maximum = DEFAULT_GRIPPER_ANGLE_LIMITS
        if not minimum <= angle_deg <= maximum:
            raise ValueError("Gripper angle exceeds configured limits")
        self._command_calibrated_angle("gripper", angle_deg)

    def set_calibrated_angle_for_test(self, joint: str, angle_deg: float) -> None:
        """Command one joint through the default calibration, bypassing arm limits."""
        self._command_calibrated_angle(joint, angle_deg)

    def _command_calibrated_angle(self, joint: str, angle_deg: float) -> None:
        _require_finite(angle_deg, f"{joint} angle")
        calibration = getattr(self.calibration, joint, None)
        servo = getattr(self, joint, None)
        if not isinstance(calibration, ServoAngleCalibration) or servo is None:
            raise ValueError("joint must be shoulder, elbow, or gripper")
        servo.set_pos(calibration.to_servo_command(angle_deg))

    def cleanup(self) -> None:
        self.shoulder.stop()
        self.elbow.stop()
        self.gripper.stop()


def _validate_requested_angles(
    shoulder_deg: float,
    elbow_deg: float,
    geometry: ArmGeometry,
    joint_limits: JointLimits,
) -> None:
    _require_finite(shoulder_deg, "shoulder angle")
    _require_finite(elbow_deg, "elbow angle")
    _validate_joint_limits(joint_limits)
    if not joint_limits[0][0] <= shoulder_deg <= joint_limits[0][1]:
        raise ValueError("Shoulder angle exceeds configured limits")
    if not joint_limits[1][0] <= elbow_deg <= joint_limits[1][1]:
        raise ValueError("Elbow angle exceeds configured limits")
    elbow_position, hand_position = forward_kinematics(
        shoulder_deg, elbow_deg, geometry
    )
    reasons = _position_rejection_reasons(elbow_position, hand_position, geometry)
    if reasons:
        raise ValueError("; ".join(reasons))


def _rejection_reasons(
    shoulder_deg: float,
    elbow_deg: float,
    elbow_position: Point,
    hand_position: Point,
    geometry: ArmGeometry,
    joint_limits: JointLimits,
) -> Tuple[str, ...]:
    reasons = []
    epsilon = 1e-8
    if not (
        joint_limits[0][0] - epsilon
        <= shoulder_deg
        <= joint_limits[0][1] + epsilon
    ):
        reasons.append("shoulder angle outside configured limits")
    if not (
        joint_limits[1][0] - epsilon
        <= elbow_deg
        <= joint_limits[1][1] + epsilon
    ):
        reasons.append("elbow angle outside configured limits")
    reasons.extend(_position_rejection_reasons(elbow_position, hand_position, geometry))
    return tuple(reasons)


def _position_rejection_reasons(
    elbow_position: Point,
    hand_position: Point,
    geometry: ArmGeometry,
) -> Tuple[str, ...]:
    reasons = []
    if hand_position[0] < geometry.minimum_hand_x_inches - 1e-8:
        reasons.append("hand would cross the left table edge")
    if elbow_position[0] > hand_position[0] + 1e-8:
        reasons.append("elbow must remain left of the hand")
    if geometry.obstacle_center is not None and any(
        _segment_intersects_circle(start, end, geometry.obstacle_center, geometry.obstacle_radius_inches)
        for start, end in (
            ((0.0, 0.0), elbow_position),
            (elbow_position, hand_position),
        )
    ):
        reasons.append("arm would intersect the right-side obstacle")
    if geometry.upper_left_wire_center is not None and any(
        _segment_intersects_circle(
            start,
            end,
            geometry.upper_left_wire_center,
            geometry.upper_left_wire_radius_inches,
        )
        for start, end in (
            ((0.0, 0.0), elbow_position),
            (elbow_position, hand_position),
        )
    ):
        reasons.append("arm would enter the upper-left wire keepout")
    return tuple(reasons)


def _segment_intersects_circle(
    start: Point,
    end: Point,
    center: Point,
    radius: float,
) -> bool:
    epsilon = 1e-8
    segment_x = end[0] - start[0]
    segment_y = end[1] - start[1]
    length_squared = segment_x * segment_x + segment_y * segment_y
    if length_squared <= epsilon:
        closest = start
    else:
        fraction = (
            (center[0] - start[0]) * segment_x
            + (center[1] - start[1]) * segment_y
        ) / length_squared
        fraction = max(0.0, min(1.0, fraction))
        closest = (
            start[0] + fraction * segment_x,
            start[1] + fraction * segment_y,
        )
    distance_squared = (closest[0] - center[0]) ** 2 + (
        closest[1] - center[1]
    ) ** 2
    return distance_squared <= radius * radius + epsilon


def _validate_joint_limits(joint_limits: JointLimits) -> None:
    if len(joint_limits) != 2:
        raise ValueError("joint_limits must contain shoulder and elbow ranges")
    for minimum, maximum in joint_limits:
        _require_finite(minimum, "joint minimum")
        _require_finite(maximum, "joint maximum")
        if minimum > maximum:
            raise ValueError("Joint minimum must not exceed its maximum")


def _require_finite(value: float, name: str) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


def _normalize_degrees(angle: float) -> float:
    normalized = (angle + 180.0) % 360.0 - 180.0
    return 180.0 if math.isclose(normalized, -180.0, abs_tol=1e-10) else normalized


def _same_configuration(first: IKSolution, second: IKSolution) -> bool:
    return (
        abs(_normalize_degrees(first.shoulder_deg - second.shoulder_deg)) < 1e-7
        and abs(_normalize_degrees(first.elbow_deg - second.elbow_deg)) < 1e-7
    )