"""Tension the bottom bars must resist at the supports (NBR 6118:2026 18.3.2.4)."""

from src.loading.forces import design_effort_elu

ZERO_MOMENT_TOLERANCE = 1e-3  # kN.m, support moments up to this are read as null
LARGE_NEGATIVE_SUPPORT_RATIO = 0.5  # |M_apoio| / M_vão above which 1/4 applies
SHARE_SMALL_SUPPORT_MOMENT = 1 / 3
SHARE_LARGE_NEGATIVE_SUPPORT_MOMENT = 1 / 4


def support_area_share(support_moment: float, span_moment: float) -> float:
    """Return the share of the span's area the bars carried to a support must reach

    One quarter when the support moment is negative and its absolute value exceeds half the span moment; one third when it is null or a smaller negative one.

    Args:
        support_moment: Characteristic moment on the support (kN.m), null or
            negative; a positive one is not covered by this rule.
        span_moment: Characteristic maximum positive moment of the span (kN.m).

    References:
        ABNT NBR 6118:2026 — Section 18.3.2.4-c
    """
    is_large_negative = (
        support_moment < 0
        and abs(support_moment) > LARGE_NEGATIVE_SUPPORT_RATIO * span_moment
    )
    if is_large_negative:
        return SHARE_LARGE_NEGATIVE_SUPPORT_MOMENT
    return SHARE_SMALL_SUPPORT_MOMENT


def outer_support_force(
    support_moment: float,
    effective_depth: float,
    stress_block_depth: float,
    moment_shift: float,
    design_shear: float,
) -> float:
    """Calculate the tensile force the bars must resist at an end support

    The design moment over the lever arm, counted only when it tensions the bars, plus the shear force times the moment shift over the effective depth. There is no axial force in this work.

    Args:
        support_moment: Characteristic bending moment on the support (kN.m),
            positive when it tensions the bars.
        effective_depth: Effective depth d (cm).
        stress_block_depth: Rectangular stress block depth y (cm); the lever
            arm is d minus half of it.
        moment_shift: Moment shift a_l (cm).
        design_shear: Design shear force V_Sd at the support (kN).

    Returns:
        Force F_sd in kN.

    References:
        ABNT NBR 6118:2026 — Section 18.3.2.4-b
    """
    design_moment = design_effort_elu(support_moment * 100)  # kN.cm
    lever_arm = effective_depth - stress_block_depth / 2  # cm
    shear_force = (moment_shift / effective_depth) * design_shear  # kN
    return max(design_moment / lever_arm, 0.0) + shear_force
