from dataclasses import dataclass

from src.errors import EnginePreconditionError
from src.properties.steel import Steel
from src.structural_elements.rebar import HookGeometry

SIDES = 2  # one bar on each side face of the web


@dataclass(kw_only=True)
class DetailedSkinBars:
    """The skin bars of a beam, or a piece of them: identical bars in rows, one bar on each side face per row

    Positions follow the beam's analysis axis. The straight segment runs from the outer face of the left end to the outer face of the right end; a hook, bent horizontally into the web, adds its extra cut length beyond that.

    Attributes:
        start_pillar_id: First pillar the bars cross.
        end_pillar_id: Last pillar the bars cross.
        diameter_mm: Bar diameter φ (mm).
        heights: Height of each row's bar axis, from the bottom face of the section, bottom to top (cm).
        start: Left end of the bars (cm).
        end: Right end of the bars (cm).
        left_hook: Geometry of the left hook, or None without one.
        right_hook: Geometry of the right hook, or None without one.
        left_hook_length: Extra cut length of the left hook, zero without one (cm).
        right_hook_length: Extra cut length of the right hook, zero without one (cm).
        mark: Bar mark (N1, N2, …), None until marks are assigned.

    References:
        ABNT NBR 6118:2026 — Section 17.3.5.2.3
    """

    start_pillar_id: str
    end_pillar_id: str
    diameter_mm: float
    steel: Steel
    heights: tuple[float, ...]  # cm
    start: float  # cm
    end: float  # cm
    left_hook: HookGeometry | None = None
    right_hook: HookGeometry | None = None
    left_hook_length: float = 0.0  # cm
    right_hook_length: float = 0.0  # cm
    mark: str | None = None

    def __post_init__(self) -> None:
        """Validate the rows and the extent

        Raises:
            EnginePreconditionError: If there are no rows or the bars end before they start.
        """
        if not self.heights:
            raise EnginePreconditionError("Skin bars need at least one row.")
        if self.end < self.start:
            raise EnginePreconditionError(
                f"Skin bars cannot end before they start. Got start={self.start}, end={self.end} cm."
            )

    @property
    def span_name(self) -> str:
        """Return the pillars the bars run between, e.g. "P1–P3" """
        return f"{self.start_pillar_id}–{self.end_pillar_id}"

    @property
    def quantity(self) -> int:
        """Return the number of bars: one on each side face per row"""
        return SIDES * len(self.heights)

    @property
    def straight_length(self) -> float:
        """Return the length of the straight segment (cm)"""
        return self.end - self.start

    @property
    def total_length(self) -> float:
        """Return the cut length of one bar (cm): straight segment plus hooks"""
        return self.straight_length + self.left_hook_length + self.right_hook_length
