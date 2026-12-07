"""Choices offered by the engine for every option field (keys only, no labels).

Read once from the engine by the adapters; the presentation maps each key to
its pt-BR label. Nothing here is a fixed list of the UI.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ThicknessOption:
    """A nominal wall thickness and the coatings tabulated for it

    Attributes:
        nominal_cm: Nominal thickness (cm).
        coatings_cm: Coating thicknesses per face available for it (cm).
    """

    nominal_cm: float
    coatings_cm: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class MasonryOption:
    """A masonry type of NBR 6120 Table 2

    Attributes:
        key: Engine description of the masonry type.
        thicknesses: Tabulated nominal thicknesses.
    """

    key: str
    thicknesses: tuple[ThicknessOption, ...]


@dataclass(frozen=True, slots=True)
class CoveringOption:
    """A floor covering of NBR 6120 Table 4

    Attributes:
        key: Engine description of the covering.
        thicknesses_cm: Tabulated thicknesses (cm); a single None for a
            covering tabulated without one.
    """

    key: str
    thicknesses_cm: tuple[float | None, ...]


@dataclass(frozen=True, slots=True)
class EngineOptions:
    """Keys of every option the engine accepts, in display order

    Attributes:
        usages_by_category: (category key, usage keys) pairs of NBR 6120 Table 10;
            some categories have no usages.
        coverings: Floor coverings of NBR 6120 Table 4.
        ceilings: Ceilings, ducts and sprinklers of NBR 6120 Table 8.
        infills: Fill materials of NBR 6120 Table 7.
        log_dir: Folder where the engine writes the calculation memorial.
    """

    concrete_classes: tuple[str, ...] = ()
    steels: tuple[str, ...] = ()
    aggregates: tuple[str, ...] = ()
    exposure_classes: tuple[str, ...] = ()
    building_categories: tuple[str, ...] = ()
    alignments: tuple[str, ...] = ()
    log_levels: tuple[str, ...] = ()
    masonry: tuple[MasonryOption, ...] = ()
    usages_by_category: tuple[tuple[str, tuple[str, ...]], ...] = ()
    coverings: tuple[CoveringOption, ...] = ()
    ceilings: tuple[str, ...] = ()
    infills: tuple[str, ...] = ()
    log_dir: str = ""

    def usages_for(self, category_key: str) -> tuple[str, ...]:
        """Return the slab usages of a building category (empty if it has none)"""
        return dict(self.usages_by_category).get(category_key, ())
