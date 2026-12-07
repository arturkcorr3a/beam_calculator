"""Rebuild pavement domain objects from a plain dict."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from enum import Enum
from typing import cast

from src.config import AppConfig
from src.config_options import Aggregate, ExposureClass, OccupancyCategory
from src.errors import MalformedFileError
from src.pavement_elements.continuous_beam import ContinuousBeam, WallDefinition
from src.pavement_elements.geometry_utils import Alignment
from src.pavement_elements.pavement import Pavement
from src.pavement_elements.pillar import Pillar
from src.pavement_elements.slab import PermanentLoadDefinition, Slab
from src.persistency.schema import (
    BeamDict,
    ConfigDict,
    PavementDict,
    PillarDict,
    SlabDict,
    WallDict,
)
from src.properties.concrete import Concrete
from src.properties.steel import Steel

BEAM_CONTEXT = "Beam"
CONFIG_CONTEXT = "Config"
DOCUMENT_CONTEXT = "Document"
LAYER_CONTEXT = "Slab layer"
PILLAR_CONTEXT = "Pillar"
SLAB_CONTEXT = "Slab"
WALL_CONTEXT = "Wall"


def _require[T](
    data: Mapping[str, object], key: str, context: str, expected: type[T]
) -> T:
    """Fetches a required key from a mapping, raising a clear error if absent.

    The type parameter T is inferred from the expected argument.

    Args:
        data: The mapping to read from.
        key: The key that must be present.
        context: A short description of what is being parsed, used in the error message.
        expected: The type the value is expected to have; used only to infer T.

    Returns:
        The value stored at key, typed as T.

    Raises:
        MalformedFileError: If key is missing from data.
    """
    if key not in data:
        raise MalformedFileError(f"missing '{key}' in {context}")
    return cast(T, data[key])


def _parse_enum[E: Enum](
    data: Mapping[str, object],
    key: str,
    context: str,
    enum_type: type[E],
    *,
    by_name: bool = False,
) -> E:
    """Fetches a required key and converts it to a member of enum_type.

    Args:
        data: The mapping to read from.
        key: The key that must be present.
        context: A short description of what is being parsed, used in the error message.
        enum_type: The enum the stored value must belong to.
        by_name: Look the member up by its name (e.g. "C30") instead of its value.

    Returns:
        The enum member matching the stored value.

    Raises:
        MalformedFileError: If key is missing from data or its value matches no member.
    """
    raw = _require(data, key, context, object)
    try:
        return enum_type[str(raw)] if by_name else enum_type(raw)
    except KeyError, ValueError:
        raise MalformedFileError(f"invalid {key} '{raw}' in {context}") from None


def _wall_from_dict(data: WallDict | None) -> WallDefinition | None:
    """Rebuilds a wall definition from its serialized dict.

    Args:
        data: The serialized wall mapping, or None for a beam without a wall.

    Returns:
        The reconstructed wall definition, or None without a wall.

    Raises:
        MalformedFileError: If a required key is missing or the removed 'structural' key is present.
    """
    if data is None:
        return None
    if "structural" in data:
        raise MalformedFileError(
            f"'structural' in {WALL_CONTEXT} is no longer supported (structural masonry was removed)"
        )
    return WallDefinition(
        masonry_type=_require(data, "masonry_type", WALL_CONTEXT, str),
        nominal_thickness=_require(data, "nominal_thickness", WALL_CONTEXT, float),
        coating_thickness=_require(data, "coating_thickness", WALL_CONTEXT, int),
    )


def _pillar_from_dict(data: PillarDict) -> Pillar:
    """Rebuilds a pillar from its serialized dict.

    The pillar receives a freshly generated id; the caller is responsible for
    mapping the saved id to it.

    Args:
        data: The serialized pillar mapping.

    Returns:
        The reconstructed pillar.

    Raises:
        MalformedFileError: If a required key is missing.
    """
    return Pillar(
        x=_require(data, "x", PILLAR_CONTEXT, float),
        y=_require(data, "y", PILLAR_CONTEXT, float),
        width=_require(data, "width", PILLAR_CONTEXT, float),
        depth=_require(data, "depth", PILLAR_CONTEXT, float),
    )


def _beam_from_dict(data: BeamDict, remap: Callable[[str], str]) -> ContinuousBeam:
    """Rebuilds a continuous beam from its serialized dict.

    Pillar references are translated through remap so they point at the freshly
    reconstructed pillars.

    Args:
        data: The serialized beam mapping.
        remap: Translates a saved pillar id to its reconstructed id.

    Returns:
        The reconstructed continuous beam.

    Raises:
        MalformedFileError: If a required key is missing, the alignment is invalid, or a pillar reference is unknown.
    """
    wall = _wall_from_dict(
        cast(WallDict | None, _require(data, "wall", BEAM_CONTEXT, object))
    )
    alignment_value = _require(data, "alignment", BEAM_CONTEXT, str)

    try:
        alignment = Alignment(alignment_value)
    except ValueError:
        raise MalformedFileError(
            f"invalid beam alignment '{alignment_value}'"
        ) from None

    return ContinuousBeam(
        pillar_ids=[
            remap(pid)
            for pid in cast(list[str], _require(data, "pillar_ids", BEAM_CONTEXT, list))
        ],
        reference_pillar_id=remap(
            _require(data, "reference_pillar_id", BEAM_CONTEXT, str)
        ),
        width=_require(data, "width", BEAM_CONTEXT, float),
        alignment=alignment,
        wall=wall,
    )


def _layer_from_dict(data: object, key: str) -> PermanentLoadDefinition:
    """Rebuilds a floor finish or infill layer from its serialized dict.

    Args:
        data: The serialized layer mapping, or None without the layer.
        key: The slab key the layer was read from, used in the error message.

    Returns:
        The reconstructed layer; an empty one when data is None.

    Raises:
        MalformedFileError: If the layer is not a mapping, its material is
            missing or not a text, or its thickness is not a number.
    """
    if data is None:
        return PermanentLoadDefinition("", None)
    if not isinstance(data, Mapping):
        raise MalformedFileError(f"'{key}' in {SLAB_CONTEXT} must be a mapping")
    layer = cast(Mapping[str, object], data)
    material = _require(layer, "material", LAYER_CONTEXT, object)
    thickness = layer.get("thickness")
    if not isinstance(material, str):
        raise MalformedFileError(f"invalid material '{material}' in {LAYER_CONTEXT}")
    if thickness is not None and (
        isinstance(thickness, bool) or not isinstance(thickness, int | float)
    ):
        raise MalformedFileError(f"invalid thickness '{thickness}' in {LAYER_CONTEXT}")
    return PermanentLoadDefinition(
        material, None if thickness is None else float(thickness)
    )


def _ceiling_from_dict(data: SlabDict) -> str:
    """Return the slab's ceiling description; empty when the key is absent or None

    Raises:
        MalformedFileError: If the ceiling is not a text.
    """
    ceiling = cast(object, data.get("ceiling_finish"))
    if ceiling is None:
        return ""
    if not isinstance(ceiling, str):
        raise MalformedFileError(
            f"invalid ceiling_finish '{ceiling}' in {SLAB_CONTEXT}"
        )
    return ceiling


def _slab_from_dict(data: SlabDict, remap: Callable[[str], str]) -> Slab:
    """Rebuilds a slab from its serialized dict.

    Corner pillar references are translated through remap so they point at the
    freshly reconstructed pillars.

    Args:
        data: The serialized slab mapping.
        remap: Translates a saved pillar id to its reconstructed id.

    Returns:
        The reconstructed slab, with its floor finish, ceiling and infill.
        Missing layer keys (older files) mean no layer, and a missing lowered
        key defaults to 0 cm. The scalar ``permanent_load`` of older files is
        ignored.

    Raises:
        MalformedFileError: If a required key is missing, a layer is malformed
            or a pillar reference is unknown.
    """
    corners = tuple(
        remap(pid)
        for pid in cast(
            list[str], _require(data, "corner_pillar_ids", SLAB_CONTEXT, list)
        )
    )
    return Slab(
        corner_pillar_ids=cast(tuple[str, str, str, str], corners),
        local=_require(data, "local", SLAB_CONTEXT, str),
        top_finish=_layer_from_dict(data.get("top_finish"), "top_finish"),
        ceiling_finish=_ceiling_from_dict(data),
        infill=_layer_from_dict(data.get("infill"), "infill"),
        lowered=data.get("lowered", 0),
    )


def pavement_from_dict(data: PavementDict) -> Pavement:
    """Rebuilds an unresolved pavement from a plain dict.

    Pillars are recreated first so that a mapping from each saved pillar id to its freshly generated id can be built; beam and slab pillar references are translated through that mapping before the elements are constructed. The returned pavement mirrors a freshly built one: the caller is expected to run resolve() next.

    Args:
        data: A dict as produced by pavement_to_dict.

    Returns:
        The reconstructed, unresolved pavement.

    Raises:
        MalformedFileError: If a required key is missing, an enum value is invalid, or a beam/slab references an unknown pillar.
    """
    pavement = Pavement()
    id_map: dict[str, str] = {}  # saved pillar id -> newly generated pillar id

    for pillar_data in cast(
        list[PillarDict], _require(data, "pillars", DOCUMENT_CONTEXT, list)
    ):
        pillar = _pillar_from_dict(pillar_data)
        saved_id = _require(pillar_data, "id", PILLAR_CONTEXT, str)
        id_map[saved_id] = pillar.id
        pavement.add_pillar(pillar)

    def _remap(old_id: str) -> str:
        """Translates a saved pillar id to its reconstructed id.

        Args:
            old_id: The pillar id stored in the file.

        Returns:
            The id of the freshly reconstructed pillar.

        Raises:
            MalformedFileError: If old_id was not among the file's pillars.
        """
        try:
            return id_map[old_id]
        except KeyError:
            raise MalformedFileError(f"references unknown pillar '{old_id}'") from None

    for beam_data in cast(
        list[BeamDict], _require(data, "beams", DOCUMENT_CONTEXT, list)
    ):
        pavement.add_beam(_beam_from_dict(beam_data, _remap))

    for slab_data in cast(
        list[SlabDict], _require(data, "slabs", DOCUMENT_CONTEXT, list)
    ):
        pavement.add_slab(_slab_from_dict(slab_data, _remap))

    return pavement


def config_from_dict(data: ConfigDict) -> AppConfig:
    """Rebuilds an AppConfig from its serialized dict.

    Args:
        data: The serialized config mapping.

    Returns:
        The reconstructed AppConfig.

    Raises:
        MalformedFileError: If a required key is missing or a choice field holds an
            unknown option.
    """
    return AppConfig(
        aggregate=_parse_enum(data, "aggregate", CONFIG_CONTEXT, Aggregate),
        max_aggregate_size=_require(data, "max_aggregate_size", CONFIG_CONTEXT, float),
        max_bar_types=_require(data, "max_bar_types", CONFIG_CONTEXT, int),
        max_layers=_require(data, "max_layers", CONFIG_CONTEXT, int),
        pavement_concrete=_parse_enum(
            data, "pavement_concrete", CONFIG_CONTEXT, Concrete, by_name=True
        ),
        pavement_steel=_parse_enum(
            data, "pavement_steel", CONFIG_CONTEXT, Steel, by_name=True
        ),
        building_category=_parse_enum(
            data, "building_category", CONFIG_CONTEXT, OccupancyCategory
        ),
        exposure_class=_parse_enum(
            data, "exposure_class", CONFIG_CONTEXT, ExposureClass
        ),
        ceiling_height=_require(data, "ceiling_height", CONFIG_CONTEXT, float),
    )
