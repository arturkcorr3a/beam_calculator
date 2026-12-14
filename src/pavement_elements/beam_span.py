from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

from src.errors import EnginePreconditionError, InputError
from src.loading.load_component import LoadComponent
from src.pavement_elements.geometry_utils import Axis, effective_span
from src.pavement_elements.pillar import Pillar
from src.reinforcement.stirrups import Stirrups

if TYPE_CHECKING:
    from src.checkers.deformation_check_result import DeformationCheckResult
    from src.pavement_elements.continuous_beam import ContinuousBeam
    from src.pavement_elements.slab import Slab
    from src.reinforcement.skin_reinforcement import SkinReinforcement


@dataclass
class Span:
    """
    One span of a ContinuousBeam — the segment between two consecutive pillars.

    supported_slab_ids is populated by Pavement.validate() after slab resolution;
    a span on an interior edge will list both adjacent slabs.
    """

    beam: ContinuousBeam
    start_pillar_id: str
    end_pillar_id: str
    supported_slabs: tuple[Slab | None, Slab | None] = field(
        default_factory=lambda: (None, None), init=False
    )
    permanent_load: float = field(default=0.0, init=False)  # kN/m
    variable_load: float = field(default=0.0, init=False)  # kN/m
    psi_2: float = field(
        default=0.0, init=False
    )  # largest quasi-permanent reduction factor of the variable loads
    characteristic_shear_force: float = field(
        default=0.0, init=False
    )  # kN, greatest |V| inside the span, set when stirrups are dimensioned
    stirrups: Stirrups = field(init=False)
    skin_reinforcement: SkinReinforcement | None = field(
        default=None, init=False
    )  # the beam's, shared by all its spans; None when the beam is too low to need it
    deflection_check: DeformationCheckResult | None = field(
        default=None, init=False
    )  # ELS-DEF verification at the span's design point of greatest long-term deflection
    deflection_position: float | None = field(
        default=None, init=False
    )  # cm, position of that point along the beam
    load_components: list[LoadComponent] = field(
        default_factory=list[LoadComponent], init=False
    )

    def get_length(self, pillar_registry: dict[str, Pillar]) -> float:
        """Returns the span's length (cm) from the supporting pillars."""
        axis = self.beam.axis
        start_pillar = pillar_registry[self.start_pillar_id]
        end_pillar = pillar_registry[self.end_pillar_id]
        if axis == Axis.X:
            return abs(end_pillar.x - start_pillar.x)
        elif axis == Axis.Y:
            return abs(end_pillar.y - start_pillar.y)
        else:
            raise EnginePreconditionError("Invalid axis for length calculation.")

    def get_effective_length(
        self, pillar_registry: dict[str, Pillar], height: float | None = None
    ) -> float:
        """Return the span's effective length (cm) for structural analysis

        Args:
            height: Beam height used for the 0.3 h cap (cm). Defaults to the
                beam's current height.

        References:
            ABNT NBR 6118:2014 — Section 14.6.2.4
        """
        # NOTE the 0.3 * h cap is disabled - see effective_span() for details
        axis = cast(Axis, self.beam.axis)
        start_pillar = pillar_registry[self.start_pillar_id]
        end_pillar = pillar_registry[self.end_pillar_id]
        return effective_span(
            self.get_length(pillar_registry),
            start_pillar.get_parallel_extent(axis),
            end_pillar.get_parallel_extent(axis),
            self.beam.height if height is None else height,
        )

    def contains_pillar(self, pillar_id: str) -> bool:
        """Checks if the span contains a specific pillar ID."""
        return pillar_id == self.start_pillar_id or pillar_id == self.end_pillar_id

    def add_supported_slab(self, slab: Slab) -> None:
        """Adds a slab to the supported_slab_ids tuple."""
        if self.supported_slabs[0] is None:
            self.supported_slabs = (slab, self.supported_slabs[1])
        elif self.supported_slabs[1] is None:
            self.supported_slabs = (self.supported_slabs[0], slab)
        else:
            raise InputError(
                f"Span between '{self.start_pillar_id}' and '{self.end_pillar_id}' already supports two slabs."
            )

    def get_other_supported_slab(self, slab: Slab) -> Slab | None:
        """Returns the other supported slab, given one of them."""
        if self.supported_slabs[0] is slab:
            return self.supported_slabs[1]
        elif self.supported_slabs[1] is slab:
            return self.supported_slabs[0]
        else:
            raise EnginePreconditionError(
                f"Slab '{slab.id}' is not supported by this span."
            )

    def add_load(
        self, load: float, permanent: bool = True, psi_2: float | None = None
    ) -> None:
        """Add a load to the span's total load

        The span keeps the largest psi_2 among its variable loads, applied to the
        whole variable load in the quasi-permanent combination.

        Args:
            load: Distributed load (kN/m).
            permanent: Whether the load is permanent; otherwise it is variable.
            psi_2: Quasi-permanent reduction factor of a variable load; ignored
                for permanent loads.

        Raises:
            EnginePreconditionError: If a variable load is added without psi_2.
        """
        if permanent:
            self.permanent_load += load
            return
        if psi_2 is None:
            raise EnginePreconditionError(
                "A variable load needs its quasi-permanent factor psi_2."
            )
        self.variable_load += load
        self.psi_2 = max(self.psi_2, psi_2)

    def add_component(
        self, component: LoadComponent, psi_2: float | None = None
    ) -> None:
        """Add a load component to the span, keeping it for the report

        The component's permanent and variable parts are added to the span
        totals exactly as ``add_load`` does; the variable part (even zero) is
        added whenever psi_2 is given.

        Args:
            component: Load to add.
            psi_2: Quasi-permanent reduction factor of the variable part;
                required when the component has a variable part.

        Raises:
            EnginePreconditionError: If the component has a variable part but no psi_2.
        """
        if component.variable and psi_2 is None:
            raise EnginePreconditionError(
                "A variable load needs its quasi-permanent factor psi_2."
            )
        self.load_components.append(component)
        self.add_load(component.permanent, permanent=True)
        if psi_2 is not None:
            self.add_load(component.variable, permanent=False, psi_2=psi_2)

    def replace_component(self, component: LoadComponent) -> None:
        """Swap the permanent load component of the same kind and source, in place

        The span's permanent load changes by the difference, and the report keeps
        the component in its original order. Used for the loads that follow the
        beam height (own weight and wall) when the height changes.

        Args:
            component: New load; its kind and source_id pick the one replaced.

        Raises:
            EnginePreconditionError: If the component has a variable part, or if
                the span has no component of that kind and source.
        """
        if component.variable:
            raise EnginePreconditionError(
                "Only permanent load components can be replaced."
            )
        for index, old in enumerate(self.load_components):
            if old.kind == component.kind and old.source_id == component.source_id:
                self.load_components[index] = component
                self.permanent_load += component.permanent - old.permanent
                return
        raise EnginePreconditionError(
            f"The span has no {component.kind} load to replace."
        )

    def set_stirrups(self, stirrups: Stirrups) -> None:
        """Sets the stirrups for this span."""
        self.stirrups = stirrups
