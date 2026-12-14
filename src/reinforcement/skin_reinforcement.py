from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil, floor
from typing import TYPE_CHECKING

from src.calculators.skin_anchorage_calculator import SkinAnchorageCalculator
from src.errors import (
    EnginePreconditionError,
    SkinReinforcementNoRoomError,
    SkinSteelError,
)
from src.logger import log_element, log_operation, logger_label
from src.properties.section_properties_calculator import (
    SectionPropertiesCalculator as section,
)
from src.properties.steel import Steel
from src.reinforcement.skin_anchorage import SkinAnchorage

if TYPE_CHECKING:
    from src.calculators.rebar_calculator import RebarCalculator
    from src.structural_elements.rectangular_beam import RectangularBeam

MIN_REQUIRED_HEIGHT = 60.0  # cm, at or below it the skin reinforcement may be omitted
MIN_RATIO = 0.10 / 100  # of the web area, per face
MAX_AREA_PER_HEIGHT = 5.0 / 100  # cm² per cm of web height (5 cm²/m), per face
MAX_SPACING = 20.0  # cm
MAX_SPACING_DEPTH_RATIO = 1 / 3  # of the effective depth d
MAX_SPACING_DIAMETER_RATIO = 15  # bar diameters, in the tensioned zone
ALLOWED_STEELS = (Steel.CA50, Steel.CA60)


@dataclass(frozen=True, slots=True)
class SkinLayout:
    """Bars of the skin reinforcement on each face of the web

    Attributes:
        diameter_mm: Bar diameter (mm).
        bars_per_face: Number of bars on each face of the web.
        spacing: Distance between consecutive bars, a whole number of centimeters (cm).
        band_start: Band edge on the bottom bars, from the bottom face (cm).
        band_end: Band edge on the top bars, from the bottom face (cm).
    """

    diameter_mm: float
    bars_per_face: int
    spacing: float
    band_start: float
    band_end: float

    @property
    def area_per_face(self) -> float:
        """Provided area on each face of the web (cm²)"""
        bar_area = section.circular_cross_sectional_area(self.diameter_mm / 10)  # cm²
        return self.bars_per_face * bar_area

    @property
    def band_height(self) -> float:
        """Height of the band between the bottom and top bars (cm)"""
        return self.band_end - self.band_start

    @property
    def edge_gap(self) -> float:
        """Distance from each band edge to the nearest skin bar; the bars are centered in the band (cm)"""
        return (self.band_height - (self.bars_per_face - 1) * self.spacing) / 2

    @property
    def heights(self) -> tuple[float, ...]:
        """Axis of each bar row, from the bottom face (cm)"""
        first = self.band_start + self.edge_gap  # cm
        return tuple(first + row * self.spacing for row in range(self.bars_per_face))


@logger_label("Skin Reinforcement - {id}")
class SkinReinforcement:
    """Lateral (skin) reinforcement of one span, on each face of the web

    The bars fill the whole web height left free by the longitudinal bars: from the last bottom layer to the last top layer. The main tension and compression bars are not counted in its area.

    Attributes:
        layout: The chosen bars; None until ``choose`` runs.
        left_anchorage: Anchorage inside the first pillar; None until ``anchor`` runs.
        right_anchorage: Anchorage inside the last pillar; None until ``anchor`` runs.

    References:
        ABNT NBR 6118:2026 — Section 17.3.5.2.3
    """

    def __init__(self, beam: RectangularBeam, id: str = "") -> None:
        """Start a span's skin reinforcement, with no bars chosen yet

        Raises:
            SkinSteelError: If the beam's steel is neither CA-50 nor CA-60.

        References:
            ABNT NBR 6118:2026 — Section 17.3.5.2.3
        """
        if beam.steel not in ALLOWED_STEELS:
            raise SkinSteelError(
                beam_height=beam.height,
                min_height=MIN_REQUIRED_HEIGHT,
                steel_grade=beam.steel.value,
            )
        self.beam = beam
        self.steel = beam.steel
        self.layout: SkinLayout | None = None
        self.left_anchorage: SkinAnchorage | None = None
        self.right_anchorage: SkinAnchorage | None = None
        self.id = id

    @staticmethod
    def is_required(height: float) -> bool:
        """Whether a beam of this height (cm) needs skin reinforcement

        References:
            ABNT NBR 6118:2026 — Section 17.3.5.2.3
        """
        return height > MIN_REQUIRED_HEIGHT

    @property
    def required_area(self) -> float:
        """Minimum area on each face of the web (cm²)

        A ratio of the web area, capped at a fixed area per meter of web height.

        References:
            ABNT NBR 6118:2026 — Section 17.3.5.2.3
        """
        web_area = self.beam.width * self.beam.height  # cm²
        return min(MIN_RATIO * web_area, MAX_AREA_PER_HEIGHT * self.beam.height)

    @staticmethod
    def max_spacing(effective_depth: float, diameter_mm: float) -> float:
        """Largest spacing between skin bars (cm)

        The least of a fixed limit, a third of d and fifteen bar diameters. The last one is recommended for the tensioned zone; it is applied to the whole band, which keeps one spacing over the web height.

        Args:
            effective_depth: Effective depth d of the section (cm).
            diameter_mm: Skin bar diameter (mm).

        References:
            ABNT NBR 6118:2026 — Section 17.3.5.2.3
            ABNT NBR 6118:2026 — Section 18.3.5
            ABNT NBR 6118:2026 — Section 17.3.3.2
        """
        return min(
            MAX_SPACING,
            MAX_SPACING_DEPTH_RATIO * effective_depth,
            MAX_SPACING_DIAMETER_RATIO * diameter_mm / 10,
        )

    def choose(self, calculators: Sequence[RebarCalculator]) -> SkinLayout:
        """Choose the span's skin bars from its dimensioned interest points

        Each point gets its own layout (see ``choose_for``), between its tensioned and compressed bars; the span keeps the one with the most bars per face, and on a tie the larger area.

        Args:
            calculators: The span's coordinated calculators.

        Raises:
            EnginePreconditionError: If no calculator is given.
            SkinReinforcementNoRoomError: Propagated from ``choose_for``.
        """
        if not calculators:
            raise EnginePreconditionError(
                "Skin reinforcement needs at least one interest point."
            )
        layouts = [self._choose_for_point(calculator) for calculator in calculators]
        self.layout = max(
            layouts, key=lambda layout: (layout.bars_per_face, layout.area_per_face)
        )
        log_element(
            f"Skin reinforcement: 2 x {self.layout.bars_per_face} φ{self.layout.diameter_mm:g} c/{self.layout.spacing:g} cm"
        )
        return self.layout

    def anchor(self, stirrup_inner_width: float, pillar_ids: tuple[str, str]) -> None:
        """Anchor the chosen bars inside the beam's first and last pillars

        The bars run continuously over the intermediate pillars, so only the end ones anchor them (see ``SkinAnchorageCalculator``).

        Args:
            stirrup_inner_width: Width between the stirrup's inner faces (cm).
            pillar_ids: The first and the last pillar of the beam.

        Raises:
            EnginePreconditionError: If the bars are not chosen yet.
            SkinAnchorageError: Propagated from ``SkinAnchorageCalculator`` if the bars do not fit inside an end pillar, even with hooks.

        References:
            ABNT NBR 6118:2026 — Section 17.3.5.2.3
        """
        if self.layout is None:
            raise EnginePreconditionError(
                "Skin bars must be chosen before they are anchored."
            )
        calculator = SkinAnchorageCalculator(
            layout=self.layout,
            steel=self.steel,
            required_area=self.required_area,
            beam_height=self.beam.height,
            stirrup_inner_width=stirrup_inner_width,
            id=self.id,
        )
        supports = self.beam.supports
        self.left_anchorage = calculator.run(supports[0], pillar_ids[0], left=True)
        self.right_anchorage = calculator.run(supports[-1], pillar_ids[1], left=False)

    def _choose_for_point(self, calculator: RebarCalculator) -> SkinLayout:
        """Choose the skin bars between a point's tensioned and compressed bars"""
        tensioned = calculator.tensioned_reinforcement
        compressed = calculator.compressed_reinforcement
        bottom, top = (
            (tensioned, compressed)
            if tensioned.is_bottom_reinforcement
            else (compressed, tensioned)
        )
        return self.choose_for(
            effective_depth=calculator.d,
            bottom_extent=bottom.face_extent(),
            top_extent=top.face_extent(),
        )

    def choose_for(
        self, *, effective_depth: float, bottom_extent: float, top_extent: float
    ) -> SkinLayout:
        """Choose the skin bars for one section

        For each available diameter, the bar count starts at the larger of the one that covers the required area and the one that keeps the bars, evenly spread over the band, within the largest spacing. The spacing is the whole number of centimeters closest to the even one that keeps the gaps at the band edges within the largest spacing, with the bars centered in the band; if there is none, a bar is added. The layout with the least provided area is kept; on a tie, the one with fewer bars.

        Args:
            effective_depth: Effective depth d of the section (cm).
            bottom_extent: Distance from the bottom face to the inner edge of the last bottom bars (cm).
            top_extent: Distance from the top face to the inner edge of the last top bars (cm).

        Raises:
            SkinReinforcementNoRoomError: If the bottom and top bars leave no band between them, or too little for whole-centimeter spacing.

        References:
            ABNT NBR 6118:2026 — Section 17.3.5.2.3
            ABNT NBR 6118:2026 — Section 18.3.5
        """
        band_start = bottom_extent  # cm
        band_end = self.beam.height - top_extent  # cm
        band_height = band_end - band_start  # cm
        if band_height <= 0:
            raise SkinReinforcementNoRoomError(
                f"No room for skin reinforcement: the bottom bars ({bottom_extent:.2f} cm) "
                f"and the top bars ({top_extent:.2f} cm) fill the {self.beam.height:g} cm web.",
                band_height=band_height,
            )
        required_area = self.required_area  # cm²
        options: list[SkinLayout] = []
        for diameter_mm in self.steel.available_sizes:
            bar_area = section.circular_cross_sectional_area(diameter_mm / 10)  # cm²
            spacing_limit = self.max_spacing(effective_depth, diameter_mm)  # cm
            bars = max(
                ceil(required_area / bar_area),
                ceil(band_height / spacing_limit) - 1,
                1,
            )
            spacing = _whole_spacing(band_height, bars, spacing_limit)  # cm
            while spacing is None:
                bars += 1
                spacing = _whole_spacing(band_height, bars, spacing_limit)
            layout = SkinLayout(
                diameter_mm=diameter_mm,
                bars_per_face=bars,
                spacing=spacing,
                band_start=band_start,
                band_end=band_end,
            )
            if layout.edge_gap <= 0:
                raise SkinReinforcementNoRoomError(
                    f"No room for skin reinforcement: {bars} bars per face do not fit "
                    f"in the {band_height:.2f} cm band at whole-centimeter spacing.",
                    band_height=band_height,
                    bars_per_face=bars,
                )
            options.append(layout)
        layout = min(
            options, key=lambda option: (option.area_per_face, option.bars_per_face)
        )
        log_operation(
            f"Skin band {band_start:.2f}–{band_end:.2f} cm from the bottom face; "
            f"As,skin = {required_area:.3f} cm²/face; {layout.bars_per_face} φ{layout.diameter_mm:g} c/{layout.spacing:g} cm "
            f"({layout.area_per_face:.3f} cm²/face)"
        )
        return layout


def _whole_spacing(band_height: float, bars: int, spacing_limit: float) -> int | None:
    """Whole-centimeter spacing of bars centered in a band; None if none keeps the edge gaps within the limit

    Args:
        band_height: Height of the band (cm).
        bars: Number of bars in the band.
        spacing_limit: Largest spacing, also between the end bars and the band edges (cm).
    """
    if bars == 1:
        return (
            max(1, min(round(band_height / 2), floor(spacing_limit)))
            if band_height / 2 <= spacing_limit
            else None
        )
    lowest = max(1, ceil((band_height - 2 * spacing_limit) / (bars - 1)))  # cm
    highest = floor(spacing_limit)  # cm
    if lowest > highest:
        return None
    return min(max(round(band_height / (bars + 1)), lowest), highest)
