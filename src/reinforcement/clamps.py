from dataclasses import dataclass

from src.properties.section_properties_calculator import (
    SectionPropertiesCalculator as section,
)


@dataclass(frozen=True, kw_only=True)
class ClampDesign:
    """Store the values that sized a set of clamps

    Attributes:
        force_on_rebar: Tensile force to anchor at the extremity, R_sd, in kN.
        force_on_clamp: Share of R_sd the clamps carry, R_sc, in kN.
        required_area: Required clamp steel area A_sc in cm².
        available_length: Anchorage length available to the bars in cm.
        necessary_length: Anchorage length the bars would need in cm.
    """

    force_on_rebar: float
    force_on_clamp: float
    required_area: float
    available_length: float
    necessary_length: float


@dataclass(frozen=True, kw_only=True)
class Clamps:
    """Store the U-shaped clamps that complete the anchorage at a beam extremity

    Attributes:
        diameter: Clamp bar diameter φ in mm.
        quantity: Number of clamps. Each clamp has two legs crossing the section.
        width: Clamp width in cm, equal to the stirrup width.
        length: Total clamp length l_c in cm.
        design: The values that sized the clamps; None when built by hand.
    """

    diameter: float
    quantity: int
    width: float
    length: float
    design: ClampDesign | None = None

    @property
    def area(self) -> float:
        """Return the steel area crossing the section, counting both legs of every clamp (cm²)"""
        return (
            2
            * self.quantity
            * section.circular_cross_sectional_area(self.diameter / 10)
        )
