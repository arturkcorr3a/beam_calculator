"""Type definitions for the persisted pavement document."""

from __future__ import annotations

from typing import TypedDict


class WallDict(TypedDict):
    masonry_type: str
    nominal_thickness: float
    coating_thickness: int


class PillarDict(TypedDict):
    id: str  # original id, used only as the remap key on load
    x: float
    y: float
    width: float
    depth: float


class BeamDict(TypedDict):
    pillar_ids: list[str]
    reference_pillar_id: str
    width: float
    alignment: str  # Alignment value, e.g. "bottom"
    wall: WallDict | None  # None: no wall on the beam


class LayerDict(TypedDict):
    material: str  # NBR 6120 description (Table 4 or 7)
    thickness: float | None  # cm; None for materials tabulated without one


class SlabDict(TypedDict):
    corner_pillar_ids: list[str]
    local: str
    top_finish: LayerDict | None  # None: no floor finish
    ceiling_finish: str | None  # NBR 6120 Table 8 description; None: no ceiling
    infill: LayerDict | None  # None: no infill
    lowered: int  # cm;


class ConfigDict(TypedDict):
    aggregate: str
    max_aggregate_size: float
    max_bar_types: int
    max_layers: int
    pavement_concrete: str
    pavement_steel: str
    building_category: str
    exposure_class: int
    ceiling_height: float


class PavementDict(TypedDict):
    pillars: list[PillarDict]
    beams: list[BeamDict]
    slabs: list[SlabDict]
