"""Read the skin reinforcement of a span."""

from pavement_ui.core.results.beam_design import SkinAnchorageEntry, SkinDesign
from src.reinforcement.skin_anchorage import SkinAnchorage
from src.reinforcement.skin_reinforcement import SkinReinforcement


def read_skin_design(skin: SkinReinforcement | None) -> SkinDesign | None:
    """Return the span's skin bars, the area they were chosen for and their anchorage in the end pillars; None when not required"""
    if skin is None or skin.layout is None:
        return None
    layout = skin.layout
    sides = ((True, skin.left_anchorage), (False, skin.right_anchorage))
    return SkinDesign(
        required_area_cm2=skin.required_area,
        provided_area_cm2=layout.area_per_face,
        diameter_mm=layout.diameter_mm,
        bars_per_face=layout.bars_per_face,
        spacing_cm=layout.spacing,
        band_start_cm=layout.band_start,
        band_end_cm=layout.band_end,
        anchorages=tuple(
            _anchorage(left, anchorage)
            for left, anchorage in sides
            if anchorage is not None
        ),
    )


def _anchorage(left: bool, anchorage: SkinAnchorage) -> SkinAnchorageEntry:
    return SkinAnchorageEntry(
        left=left,
        hooked=anchorage.hooked,
        good_adherence=anchorage.good_adherence,
        lb_cm=anchorage.basic_length,
        lb_nec_cm=anchorage.necessary_length,
        available_cm=anchorage.available_length,
    )
