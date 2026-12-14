"""Read the detailed longitudinal bars, skin bars and clamps of a beam, in mark order."""

import re

from pavement_ui.core.engine.keys import m_from_cm
from pavement_ui.core.results.beam_design import BarEntry, ClampEntry
from src.detailing.detailed_bar import BarRole, DetailedBar
from src.detailing.detailed_clamps import DetailedClamps
from src.detailing.detailed_skin_bars import DetailedSkinBars
from src.detailing.detailing_beam import DetailingBeam


def _mark_number(mark: str) -> int:
    """Return the mark's number (N10 → 10), so N2 sorts before N10."""
    digits = re.findall(r"\d+", mark)
    return int(digits[0]) if digits else 0


def _mark_key(bar: DetailedBar | DetailedSkinBars) -> tuple[int, str, float]:
    """Sort key: the mark's number (N2 before N10), then the run's start."""
    mark = bar.mark or ""
    return (_mark_number(mark), mark, bar.start)


def _entry(bar: DetailedBar) -> BarEntry:
    center = (
        bar.source_positions[0] if bar.source_positions else (bar.start + bar.end) / 2
    )
    return BarEntry(
        mark=bar.mark or "",
        quantity=bar.quantity,
        diameter_mm=bar.diameter_mm,
        bottom=bar.is_bottom,
        layer=bar.layer_index + 1,
        construction=bar.role is BarRole.CONSTRUCTION,
        skin=False,
        center_m=m_from_cm(center),
        start_m=m_from_cm(bar.start),
        end_m=m_from_cm(bar.end),
        left_hook_cm=bar.left_hook_length,
        right_hook_cm=bar.right_hook_length,
        total_length_cm=bar.total_length,
    )


def _skin_entry(skin: DetailedSkinBars) -> BarEntry:
    return BarEntry(
        mark=skin.mark or "",
        quantity=skin.quantity,
        diameter_mm=skin.diameter_mm,
        bottom=False,
        layer=0,
        construction=False,
        skin=True,
        center_m=m_from_cm((skin.start + skin.end) / 2),
        start_m=m_from_cm(skin.start),
        end_m=m_from_cm(skin.end),
        left_hook_cm=skin.left_hook_length,
        right_hook_cm=skin.right_hook_length,
        total_length_cm=skin.total_length,
    )


def read_bars(detailing: DetailingBeam) -> tuple[BarEntry, ...]:
    """Return every bar run and skin bar set of the detailed beam, sorted by mark and position"""
    items = sorted([*detailing.bars, *detailing.skin_bars], key=_mark_key)
    return tuple(
        _skin_entry(item) if isinstance(item, DetailedSkinBars) else _entry(item)
        for item in items
    )


def _clamp_entry(clamps: DetailedClamps) -> ClampEntry:
    return ClampEntry(
        mark=clamps.mark or "",
        quantity=clamps.quantity,
        diameter_mm=clamps.diameter_mm,
        bottom=clamps.is_bottom,
        left=clamps.left,
        bend_m=m_from_cm(clamps.position),
        leg_cm=clamps.leg_length,
        width_cm=clamps.width,
        total_length_cm=clamps.total_length,
    )


def read_clamps(detailing: DetailingBeam) -> tuple[ClampEntry, ...]:
    """Return every clamp set of the detailed beam, sorted by mark and bend position"""
    items = sorted(
        detailing.clamps,
        key=lambda c: (_mark_number(c.mark or ""), c.mark or "", c.position),
    )
    return tuple(_clamp_entry(item) for item in items)
