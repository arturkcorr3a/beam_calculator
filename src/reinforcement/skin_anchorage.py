"""Anchorage of the skin bars inside one end pillar."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SkinAnchorage:
    """How the skin bars are anchored inside one end pillar

    Attributes:
        hooked: Whether the bars end in a 90° hook, bent horizontally into the web.
        good_adherence: Whether every row of bars sits in a good bond zone.
        basic_length: Basic anchorage length l_b (cm).
        necessary_length: Necessary anchorage length l_b,nec of the final bars (cm).
        available_length: Length from the pillar's inner face to the bars' end (cm).

    References:
        ABNT NBR 6118:2026 — Sections 9.4.2.4, 9.4.2.5 and 17.3.5.2.3
    """

    hooked: bool
    good_adherence: bool
    basic_length: float
    necessary_length: float
    available_length: float
