"""Read bar layers, clamps and stirrups from the engine's reinforcement objects."""

from collections import Counter
from typing import cast

from pavement_ui.core.engine.keys import m_from_cm
from pavement_ui.core.results.reinforcement import (
    BarGroup,
    BarLayer,
    ClampSpec,
    StirrupSpec,
    StirrupZoneSpec,
)
from src.reinforcement.clamps import Clamps
from src.reinforcement.layer import Layer
from src.reinforcement.reinforcement import Reinforcement
from src.reinforcement.stirrups import Stirrups

_MM_PER_CM = 10.0


def _groups(layer: Layer) -> tuple[BarGroup, ...]:
    """Count bars per diameter, largest first (the engine repeats one Rebar object)."""
    counter = Counter(bar.diameter_mm for bar in layer.bars)
    return tuple(BarGroup(n, d) for d, n in sorted(counter.items(), reverse=True))


def read_clamp(clamps: Clamps | None) -> ClampSpec | None:
    """Map the engine's clamps of one side, with the values that sized them, or None when there are none."""
    if clamps is None:
        return None
    design = clamps.design
    return ClampSpec(
        quantity=clamps.quantity,
        diameter_mm=clamps.diameter,
        length_cm=clamps.length,
        width_cm=clamps.width,
        force_on_bars_kn=design.force_on_rebar if design else None,
        force_on_clamps_kn=design.force_on_clamp if design else None,
        required_area_cm2=design.required_area if design else None,
        available_length_cm=design.available_length if design else None,
        necessary_length_cm=design.necessary_length if design else None,
    )


def _hook(enabled: bool, length_cm: float) -> float | None:
    """Return one side's hook length (cm), or None when there is no hook."""
    return length_cm if enabled else None


def read_layers(reinforcement: Reinforcement) -> tuple[BarLayer, ...]:
    """Return the non-empty chosen layers, numbered from 1 at the reinforced face

    Each layer's height is the engine's ``y_centroid_position``, measured from
    the bottom face of the section. Hooks are read from the layer's first bar,
    the largest; every bar in a layer shares the same hooks.
    """
    return tuple(
        BarLayer(
            layer.layer_index + 1,
            layer.y_centroid_position,
            _groups(layer),
            left_clamps=read_clamp(layer.left_clamps),
            right_clamps=read_clamp(layer.right_clamps),
            left_hook_cm=_hook(
                layer.bars[0].left_hook_enabled, layer.bars[0].left_hook_length
            ),
            right_hook_cm=_hook(
                layer.bars[0].right_hook_enabled, layer.bars[0].right_hook_length
            ),
        )
        for layer in reinforcement.chosen_bars
        if layer.bars
    )


def read_stirrup(stirrups: Stirrups) -> StirrupSpec:
    """Return the chosen stirrups and their zones, with the diameter converted from cm to mm and the zone ends from cm to m"""
    diameter_cm = cast(float, stirrups.diameter)
    spacing_cm = cast(float, stirrups.spacing)
    zones = tuple(
        StirrupZoneSpec(m_from_cm(zone.start), m_from_cm(zone.end), zone.spacing)
        for zone in stirrups.zones
    )
    return StirrupSpec(diameter_cm * _MM_PER_CM, spacing_cm, zones)
