from dataclasses import dataclass
from math import ceil

from src.errors import EnginePreconditionError
from src.properties.steel import Steel
from src.reinforcement.stirrups import StirrupZone

_CONTIGUITY_TOLERANCE = 1e-6  # cm


@dataclass(kw_only=True)
class SpanStirrups:
    """The stirrups of one span, spread in zones between the inner faces of its pillars

    Each zone keeps one spacing, and neighboring zones touch: together they cover the span from the start pillar's inner face to the end pillar's.

    Attributes:
        zones: Stretches with a constant spacing, left to right (cm).
        diameter_mm: Stirrup bar diameter φ_t (mm).
        outer_width: Outer width of a stirrup: the section width minus both covers (cm).
        outer_height: Outer height of a stirrup: the section height minus both covers (cm).
        cut_length: Cut length of one stirrup (cm).
        mark: Bar mark (N1, N2, …), None until marks are assigned.
    """

    start_pillar_id: str
    end_pillar_id: str
    zones: tuple[StirrupZone, ...]
    diameter_mm: float
    steel: Steel
    outer_width: float  # cm
    outer_height: float  # cm
    cut_length: float  # cm
    mark: str | None = None

    def __post_init__(self) -> None:
        """Validate that the zones are ordered, have length and touch each other

        Raises:
            EnginePreconditionError: If there are no zones, a zone has no length, or two neighboring zones leave a gap or overlap.
        """
        if not self.zones:
            raise EnginePreconditionError("Span stirrups need at least one zone.")
        for zone in self.zones:
            if zone.end <= zone.start:
                raise EnginePreconditionError(
                    f"A stirrup zone must end after it starts. Got start={zone.start}, end={zone.end} cm."
                )
        for left, right in zip(self.zones, self.zones[1:], strict=False):
            if abs(right.start - left.end) > _CONTIGUITY_TOLERANCE:
                raise EnginePreconditionError(
                    f"Stirrup zones must touch. Got one ending at {left.end} cm and the next starting at {right.start} cm."
                )

    @property
    def zone_gaps(self) -> tuple[int, ...]:
        """Return how many gaps divide each zone, left to right

        A zone's stirrups start at its left end and divide it evenly, in as many gaps as it takes to stay within its spacing, so no gap passes the spacing, across zone boundaries included. The stirrup closing the span sits on the right end of the last zone.
        """
        return tuple(
            ceil((zone.end - zone.start) / zone.spacing - _CONTIGUITY_TOLERANCE)
            for zone in self.zones
        )

    @property
    def zone_quantities(self) -> tuple[int, ...]:
        """Return how many stirrups each zone has, left to right

        The stirrups inside a zone count in it. A stirrup on a boundary between zones counts in the denser one (the right one on a tie), as rounding moves the boundary towards the sparser one, so mirrored spans get mirrored counts. The stirrups on the span's ends count in the outer zones. A sparse zone of a single gap between denser ones has no stirrups of its own.
        """
        last = len(self.zones) - 1
        counts: list[int] = []
        for index, (zone, gaps) in enumerate(
            zip(self.zones, self.zone_gaps, strict=True)
        ):
            takes_left = index == 0 or zone.spacing <= self.zones[index - 1].spacing
            takes_right = index == last or zone.spacing < self.zones[index + 1].spacing
            counts.append(gaps - 1 + takes_left + takes_right)
        return tuple(counts)

    @property
    def quantity(self) -> int:
        """Return how many stirrups the span has"""
        return sum(self.zone_quantities)

    @property
    def start(self) -> float:
        """Return the start of the stirrups: the start pillar's inner face (cm)"""
        return self.zones[0].start

    @property
    def end(self) -> float:
        """Return the end of the stirrups: the end pillar's inner face (cm)"""
        return self.zones[-1].end
