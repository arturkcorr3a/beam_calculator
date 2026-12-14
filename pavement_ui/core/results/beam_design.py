"""Read models of a beam's design details shown in its report: loads, stirrups, anchorage, deflection."""

from dataclasses import dataclass
from enum import Enum

from pavement_ui.core.results.reinforcement import ClampSpec


class LoadSource(Enum):
    """Where a span load comes from"""

    OWN_WEIGHT = "own_weight"
    WALL = "wall"
    SLAB = "slab"
    CUSTOM = "custom"


@dataclass(frozen=True, slots=True)
class LoadEntry:
    """One uniform load on a span

    Attributes:
        source: Where the load comes from.
        source_id: Slab reacting on the span (SLAB) or the label of a custom
            load (CUSTOM); None for own weight and wall.
        g_kn_m: Permanent part (kN/m).
        q_kn_m: Variable part (kN/m).
    """

    source: LoadSource
    source_id: str | None
    g_kn_m: float
    q_kn_m: float


@dataclass(frozen=True, slots=True)
class StirrupDesign:
    """Shear design of a span's stirrups

    Attributes:
        d_cm: Effective depth used (cm), the smallest of the span's points.
        vsd_kn: Design shear force V_Sd (kN).
        vrd2_kn: Compressed strut resistance V_Rd2 (kN).
        vc_kn: Concrete contribution V_c (kN).
        vsw_kn: Contribution the stirrups must carry V_sw (kN).
        required_ratio_cm2_cm: Required A_sw/s, at least the minimum (cm²/cm).
        min_ratio_cm2_cm: Minimum A_sw/s (cm²/cm).
        provided_ratio_cm2_cm: A_sw/s of the chosen stirrups at the span ends (cm²/cm).
        max_spacing_cm: Largest spacing allowed for V_Sd (cm).

    References:
        ABNT NBR 6118:2026 — Sections 17.4.1.1.1, 17.4.2.2 and 18.3.3.2
    """

    d_cm: float
    vsd_kn: float
    vrd2_kn: float
    vc_kn: float
    vsw_kn: float
    required_ratio_cm2_cm: float
    min_ratio_cm2_cm: float
    provided_ratio_cm2_cm: float
    max_spacing_cm: float


@dataclass(frozen=True, slots=True)
class SkinAnchorageEntry:
    """Anchorage of the skin bars inside one end pillar

    Attributes:
        left: Whether the pillar is the beam's first one; otherwise the last.
        hooked: Whether the bars end in hooks bent horizontally into the web.
        good_adherence: Whether every row of bars sits in a good bond zone.
        lb_cm: Basic anchorage length l_b (cm).
        lb_nec_cm: Necessary anchorage length l_b,nec of the final bars (cm).
        available_cm: Length from the pillar's inner face to the bars' end (cm).

    References:
        ABNT NBR 6118:2026 — Sections 9.4.2.5 and 17.3.5.2.3
    """

    left: bool
    hooked: bool
    good_adherence: bool
    lb_cm: float
    lb_nec_cm: float
    available_cm: float


@dataclass(frozen=True, slots=True)
class SkinDesign:
    """Skin reinforcement of a span, on each face of the web

    Attributes:
        required_area_cm2: Minimum area per face (cm²).
        provided_area_cm2: Area of the chosen bars per face (cm²).
        diameter_mm: Bar diameter (mm).
        bars_per_face: Number of bars on each face.
        spacing_cm: Distance between the bars (cm).
        band_start_cm: Band edge on the bottom bars, from the bottom face (cm).
        band_end_cm: Band edge on the top bars, from the bottom face (cm).
        anchorages: Anchorage inside the first and the last pillar, in that order.

    References:
        ABNT NBR 6118:2026 — Sections 17.3.5.2.3 and 18.3.5
    """

    required_area_cm2: float
    provided_area_cm2: float
    diameter_mm: float
    bars_per_face: int
    spacing_cm: float
    band_start_cm: float
    band_end_cm: float
    anchorages: tuple[SkinAnchorageEntry, ...] = ()


@dataclass(frozen=True, slots=True)
class SpanDeflection:
    """Excessive deformation verification (ELS-DEF) at the span's design point of greatest deflection

    Attributes:
        position_m: Position of the point from the beam start (m).
        span_cm: Effective span the limit is taken from (cm).
        d_cm: Effective depth (cm).
        ms_knm: Service moment Ms (kN·m).
        mr_knm: Cracking moment Mr (kN·m).
        cracked: Whether Ms exceeds Mr (stage II).
        inertia_eq_cm4: Equivalent moment of inertia (cm⁴).
        immediate_cm: Immediate deflection (cm).
        long_term_cm: Total deflection at t = ∞ (cm).
        limit_cm: Limit l/250 (cm).
        passes: Whether the long-term deflection is within the limit.

    References:
        ABNT NBR 6118:2026 — Section 17.3.2
    """

    position_m: float
    span_cm: float
    d_cm: float
    ms_knm: float
    mr_knm: float
    cracked: bool
    inertia_eq_cm4: float
    immediate_cm: float
    long_term_cm: float
    limit_cm: float
    passes: bool


@dataclass(frozen=True, slots=True)
class AnchorageEntry:
    """Anchorage lengths of one tensioned layer towards one side

    Attributes:
        layer: Layer number; 1 is the closest to the tensioned face.
        left: Whether the bars are anchored towards the left.
        lb_cm: Basic anchorage length l_b (cm).
        lb_nec_cm: Necessary anchorage length l_b,nec (cm).
        hooked: Whether the bars end in a hook on that side.
        clamps: Clamps completing the anchorage on that side; None without them.

    References:
        ABNT NBR 6118:2026 — Sections 9.4.2.4 and 9.4.2.5
    """

    layer: int
    left: bool
    lb_cm: float
    lb_nec_cm: float
    hooked: bool = False
    clamps: ClampSpec | None = None


@dataclass(frozen=True, slots=True)
class ClampEntry:
    """One set of identical clamps of the detailed beam

    Attributes:
        mark: Bar mark (N1, N2, …).
        quantity: Number of clamps.
        diameter_mm: Clamp bar diameter (mm).
        bottom: Whether the clamps anchor bottom bars.
        left: Whether the clamps anchor the bars' left end; otherwise the right.
        bend_m: Position of the U's bend, from the beam start (m).
        leg_cm: Length of each leg (cm).
        width_cm: Width of the U (cm).
        total_length_cm: Cut length of one clamp (cm).
    """

    mark: str
    quantity: int
    diameter_mm: float
    bottom: bool
    left: bool
    bend_m: float
    leg_cm: float
    width_cm: float
    total_length_cm: float


@dataclass(frozen=True, slots=True)
class BarEntry:
    """One run of identical longitudinal bars of the detailed beam

    Attributes:
        mark: Bar mark (N1, N2, …).
        quantity: Number of bars in the run.
        diameter_mm: Bar diameter (mm).
        bottom: Whether the bars are at the bottom face; False for skin bars.
        layer: Layer number; 1 is the closest to the face.
        construction: Whether these are construction bars (no design point).
        skin: Whether these are skin bars, on the side faces of the web.
        center_m: Design point the bars were laid out from, from the beam start (m);
            the first of them after a merge; the run's middle for construction and skin bars.
        start_m: Left end of the straight segment (m).
        end_m: Right end of the straight segment (m).
        left_hook_cm: Extra cut length of the left hook (cm); zero without one.
        right_hook_cm: Extra cut length of the right hook (cm); zero without one.
        total_length_cm: Cut length of one bar, hooks included (cm).
    """

    mark: str
    quantity: int
    diameter_mm: float
    bottom: bool
    layer: int
    construction: bool
    skin: bool
    center_m: float
    start_m: float
    end_m: float
    left_hook_cm: float
    right_hook_cm: float
    total_length_cm: float
