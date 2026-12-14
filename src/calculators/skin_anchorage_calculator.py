from __future__ import annotations

from typing import TYPE_CHECKING

from src.calculators.anchorage_calculator import AnchorageCalculator
from src.detailing.rounding import round_up
from src.errors import SkinAnchorageError
from src.logger import log_operation, log_property, logger_label
from src.reinforcement.layer import Layer
from src.reinforcement.skin_anchorage import SkinAnchorage
from src.structural_elements.rebar import Rebar
from src.structural_elements.rectangular_beam import RectangularBeam

if TYPE_CHECKING:
    from src.properties.steel import Steel
    from src.reinforcement.skin_reinforcement import SkinLayout
    from src.structural_elements.support import Support

STRAIGHT_ALPHA = 1.0  # NBR 6118 - Section 9.4.2.5, bars without hooks
HOOKED_ALPHA = 0.7  # NBR 6118 - Section 9.4.2.5, tensioned bars with hooks
HOOK_END_COVER_RATIO = (
    3  # cover of a hooked end, in bar diameters - NBR 6118 - Section 9.4.2.5
)
_MM_PER_CM = 10.0


@logger_label("Skin Anchorage Calculator - {logging_info}")
class SkinAnchorageCalculator:
    """Anchorage of the skin bars inside the beam's end pillars

    The bars run over the whole beam, so they are anchored only in the end pillars, from the inner face: straight bars first, then 90° hooks bent horizontally into the web. There are no clamps; when neither fits, the pillar must grow.

    References:
        ABNT NBR 6118:2026 — Sections 9.4.2.3, 9.4.2.4, 9.4.2.5 and 17.3.5.2.3
    """

    def __init__(
        self,
        *,
        layout: SkinLayout,
        steel: Steel,
        required_area: float,
        beam_height: float,
        stirrup_inner_width: float,
        id: str = "",
    ) -> None:
        """Store the skin bars and the section they sit in

        Args:
            layout: The chosen skin bars.
            required_area: Minimum skin area on each face of the web, A_s,calc (cm²).
            beam_height: Section height h (cm).
            stirrup_inner_width: Width between the stirrup's inner faces (cm).
        """
        self.layout = layout
        self.steel = steel
        self.required_area = required_area
        self.beam_height = beam_height
        self.stirrup_inner_width = stirrup_inner_width
        self.id = id
        self.logging_info = id

    def run(self, support: Support, pillar_id: str, left: bool) -> SkinAnchorage:
        """Anchor the skin bars inside an end pillar, from its inner face

        The bars reach the pillar's outer face less the end cover: the nominal cover for straight ends, at least three bar diameters for hooked ones. Straight bars are kept when l_b,nec fits in that length; otherwise hooked bars, when the hooks fit in the web width (see ``hook_fits``) and their l_b,nec fits.

        Args:
            support: Extent of the end pillar along the beam.
            pillar_id: Pillar the bars end in, named in the error.
            left: Whether the pillar is the beam's first one; otherwise the last.

        Raises:
            SkinAnchorageError: If neither the straight nor the hooked bars fit inside the pillar.

        References:
            ABNT NBR 6118:2026 — Sections 9.4.2.5 and 17.3.5.2.3
        """
        self.logging_info = f"{self.id} ({pillar_id}, {'Left' if left else 'Right'})"
        pillar_width = support.right - support.left  # cm
        straight_cover = RectangularBeam.nominal_covering  # cm
        straight_room = pillar_width - straight_cover  # cm
        straight_length = self.necessary_length(hooked=False)  # cm
        log_property(
            f"Room inside the pillar for straight bars = {straight_room:.2f} cm"
        )
        if straight_length <= straight_room:
            log_operation(
                f"Skin bars anchored straight: l_b,nec = {straight_length:.2f} cm <= {straight_room:.2f} cm."
            )
            return self._anchorage(False, straight_length, straight_room)

        if not self.hook_fits:
            error = SkinAnchorageError(
                pillar_id=pillar_id,
                hooked=False,
                available_length=straight_room,
                required_length=straight_length,
                min_pillar_width=straight_length + straight_cover,
            )
            log_operation(error.message)
            raise error

        log_operation("Not enough room for straight skin bars; Adding hooks...")
        hooked_cover = self.hook_end_cover  # cm
        hooked_room = pillar_width - hooked_cover  # cm
        hooked_length = self.necessary_length(hooked=True)  # cm
        log_property(f"Room inside the pillar for hooked bars = {hooked_room:.2f} cm")
        if hooked_length <= hooked_room:
            log_operation(
                f"Skin bars anchored with hooks: l_b,nec = {hooked_length:.2f} cm <= {hooked_room:.2f} cm."
            )
            return self._anchorage(True, hooked_length, hooked_room)

        error = SkinAnchorageError(
            pillar_id=pillar_id,
            hooked=True,
            available_length=hooked_room,
            required_length=hooked_length,
            min_pillar_width=hooked_length + hooked_cover,
        )
        log_operation(error.message)
        raise error

    def _anchorage(
        self, hooked: bool, necessary_length: float, available_length: float
    ) -> SkinAnchorage:
        """Return the anchorage of the bars that fit"""
        return SkinAnchorage(
            hooked=hooked,
            good_adherence=self.good_adherence,
            basic_length=self.basic_length,
            necessary_length=necessary_length,
            available_length=available_length,
        )

    @property
    def diameter_mm(self) -> float:
        """Skin bar diameter φ (mm)"""
        return self.layout.diameter_mm

    @property
    def good_adherence(self) -> bool:
        """Whether every row of bars sits in a good bond zone

        References:
            ABNT NBR 6118:2026 — Section 9.3.1
        """
        return all(
            Layer.is_good_adherence_position(y, self.beam_height)
            for y in self.layout.heights
        )

    @property
    def basic_length(self) -> float:
        """Basic anchorage length l_b of the skin bars, in the worst bond zone of their rows (cm)

        References:
            ABNT NBR 6118:2026 — Sections 9.3.2.1 and 9.4.2.4
        """
        good_adherence = self.good_adherence
        bond_strength = AnchorageCalculator.design_bond_strength_for(
            self.diameter_mm, self.steel, good_adherence
        )  # kN/cm²
        l_b = AnchorageCalculator.basic_anchorage_length_for(
            self.diameter_mm, self.steel, bond_strength
        )  # cm
        log_property(
            f"Skin bars in a {'good' if good_adherence else 'poor'} bond zone: f_bd = {bond_strength:.4f} kN/cm²; l_b = {l_b:.2f} cm"
        )
        return l_b

    @property
    def area_ratio(self) -> float:
        """A_s,calc / A_s,ef of the skin bars: the minimum area over the provided one on each face, at most one"""
        ratio = min(self.required_area / self.layout.area_per_face, 1.0)
        log_property(
            f"A_s,calc / A_s,ef = {self.required_area:.3f} / {self.layout.area_per_face:.3f} = {ratio:.3f}"
        )
        return ratio

    def necessary_length(self, hooked: bool) -> float:
        """Necessary anchorage length l_b,nec of the skin bars, at least l_b,min (cm)

        Args:
            hooked: Whether the bars end in hooks, which reduce the length.

        References:
            ABNT NBR 6118:2026 — Section 9.4.2.5
        """
        alpha = HOOKED_ALPHA if hooked else STRAIGHT_ALPHA
        basic_length = self.basic_length  # cm
        min_length = AnchorageCalculator.min_anchorage_length_for(
            basic_length, self.diameter_mm
        )  # cm
        length = max(alpha * basic_length * self.area_ratio, min_length)
        log_property(
            f"Skin l_b,nec (α = {alpha:g}, l_b,min = {min_length:.2f} cm) = {length:.2f} cm"
        )
        return length

    @property
    def hook_fits(self) -> bool:
        """Whether the 90° hooks, bent horizontally into the web, fit in the width between the two faces' bars

        Each hook may run across the whole web, up to the axis of the opposite face's bar; the legs of both faces lie side by side. The hook height is rounded up to whole centimeters, as the bars are detailed, before it is compared.

        Raises:
            BendPinUndefinedError: Propagated from the bending pin if the norm gives none for the bar.

        References:
            ABNT NBR 6118:2026 — Section 9.4.2.3
        """
        # PAPER: room of a horizontal skin hook taken as the distance between the two faces' bar axes
        hook = Rebar.standard_hook_for(self.diameter_mm, self.steel)
        height = round_up(Rebar.hook_height_for(self.diameter_mm, hook))  # cm
        room = self.stirrup_inner_width - self.diameter_mm / _MM_PER_CM  # cm
        does_fit = height <= room
        log_property(
            f"Skin hook (D/2 + φ/2 + 8φ, rounded up) = {height:g} cm; room up to the opposite face's bar = {room:.2f} cm; Fits: {'Yes' if does_fit else 'No'}"
        )
        return does_fit

    @property
    def hook_end_cover(self) -> float:
        """Cover of a hooked end at the pillar's outer face: the nominal cover, at least three bar diameters (cm)

        References:
            ABNT NBR 6118:2026 — Section 9.4.2.5
        """
        return max(
            RectangularBeam.nominal_covering,
            HOOK_END_COVER_RATIO * self.diameter_mm / _MM_PER_CM,
        )
