"""Tests for src/calculators/skin_anchorage_calculator.py."""

import pytest

from src.calculators.skin_anchorage_calculator import SkinAnchorageCalculator
from src.config import APP_CONFIG
from src.errors import SkinAnchorageError
from src.properties.concrete import Concrete
from src.properties.steel import Steel
from src.reinforcement.skin_reinforcement import SkinLayout
from src.structural_elements.rectangular_beam import RectangularBeam
from src.structural_elements.support import Support
from tests.helpers import assert_approx

_REQUIRED_AREA = 1.2  # cm² per face
_PROVIDED_AREA = 3 * 0.502655  # cm² per face, 3 φ8


@pytest.fixture(autouse=True)
def _c25(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test with C25 concrete and CA-50 steel"""
    monkeypatch.setattr(APP_CONFIG, "pavement_concrete", Concrete.C25)
    monkeypatch.setattr(APP_CONFIG, "pavement_steel", Steel.CA50)


def _calculator(
    beam_height: float = 70.0, stirrup_inner_width: float = 20.0
) -> SkinAnchorageCalculator:
    """Build the calculator of 3 φ8 per face at 15, 25 and 35 cm, needing 1.2 cm² per face"""
    layout = SkinLayout(
        diameter_mm=8.0, bars_per_face=3, spacing=10.0, band_start=5.0, band_end=45.0
    )
    return SkinAnchorageCalculator(
        layout=layout,
        steel=Steel.CA50,
        required_area=_REQUIRED_AREA,
        beam_height=beam_height,
        stirrup_inner_width=stirrup_inner_width,
        id="V1",
    )


def _pillar(width: float) -> Support:
    """Return a first pillar of the given width along the beam, centered on x = 0 (cm)"""
    return Support(0.0, -width / 2, width / 2)


def _good_basic_length() -> float:
    """Return l_b of a φ8 CA-50 bar in a good bond zone of C25 concrete (cm)"""
    return (0.8 / 4) * Steel.CA50.fyd / (2.25 * Concrete.C25.fctd)


class TestLengths:
    """l_b and l_b,nec come from the static anchorage methods, with the skin's area ratio."""

    def test_basic_length_in_good_zone(self) -> None:
        """Rows at 15, 25 and 35 cm of a 70 cm beam lie below h − 30 = 40 cm"""
        calculator = _calculator()
        assert calculator.good_adherence, "every row in the good bond zone"
        assert_approx(calculator.basic_length, _good_basic_length(), "l_b (cm)")

    def test_poor_zone_governs(self) -> None:
        """In a 60 cm beam the 35 cm row lies above h − 30 = 30 cm, so all rows take η2 = 0.7"""
        calculator = _calculator(beam_height=60.0)
        assert not calculator.good_adherence, "one row in the poor bond zone"
        assert_approx(
            calculator.basic_length, _good_basic_length() / 0.7, "l_b grows (cm)"
        )

    def test_area_ratio(self) -> None:
        assert_approx(
            _calculator().area_ratio,
            _REQUIRED_AREA / _PROVIDED_AREA,
            "minimum over provided area per face",
            abs_tol=1e-4,
        )

    def test_necessary_lengths(self) -> None:
        calculator = _calculator()
        straight = _good_basic_length() * _REQUIRED_AREA / _PROVIDED_AREA  # cm
        assert_approx(
            calculator.necessary_length(hooked=False),
            straight,
            "α = 1.0 (cm)",
            abs_tol=1e-3,
        )
        assert_approx(
            calculator.necessary_length(hooked=True),
            0.7 * straight,
            "α = 0.7 (cm)",
            abs_tol=1e-3,
        )

    def test_minimum_length(self) -> None:
        """A tiny required area leaves l_b,min = max(0.3 l_b, 10φ, 10 cm)"""
        calculator = _calculator()
        calculator.required_area = 0.01
        assert_approx(
            calculator.necessary_length(hooked=False),
            max(0.3 * _good_basic_length(), 10.0),
            "l_b,min (cm)",
        )


class TestRun:
    """Straight bars first, then hooks; no clamps, so the pillar must grow."""

    def test_wide_pillar_keeps_straight_bars(self) -> None:
        cover = RectangularBeam.nominal_covering  # cm
        anchorage = _calculator().run(_pillar(40.0), "P1", left=True)
        assert not anchorage.hooked, "straight bars fit in 40 cm"
        assert_approx(
            anchorage.available_length, 40.0 - cover, "outer face less the cover (cm)"
        )
        assert_approx(
            anchorage.necessary_length,
            _good_basic_length() * _REQUIRED_AREA / _PROVIDED_AREA,
            "straight l_b,nec (cm)",
            abs_tol=1e-3,
        )
        assert_approx(anchorage.basic_length, _good_basic_length(), "l_b (cm)")

    def test_medium_pillar_takes_hooks(self) -> None:
        """24 cm hold the hooked bars (about 16.8 cm) but not the straight ones (about 24 cm)"""
        anchorage = _calculator().run(_pillar(24.0), "P1", left=True)
        assert anchorage.hooked, "hooks once the straight bars do not fit"
        assert_approx(
            anchorage.necessary_length,
            0.7 * _good_basic_length() * _REQUIRED_AREA / _PROVIDED_AREA,
            "hooked l_b,nec (cm)",
            abs_tol=1e-3,
        )
        assert anchorage.necessary_length <= anchorage.available_length, "it fits"

    def test_hooked_end_cover(self) -> None:
        """A hooked end keeps at least three bar diameters to the outer face"""
        calculator = _calculator()
        anchorage = calculator.run(_pillar(24.0), "P1", left=True)
        assert_approx(
            anchorage.available_length,
            24.0 - max(RectangularBeam.nominal_covering, 2.4),
            "outer face less max(c_nom, 3φ) (cm)",
        )

    def test_short_pillar_raises_with_hooks(self) -> None:
        with pytest.raises(SkinAnchorageError, match="Increase the pillar") as info:
            _calculator().run(_pillar(15.0), "P4", left=False)
        error = info.value
        assert error.pillar_id == "P4", "names the pillar"
        assert error.hooked, "the hooks fit, so they were tried"
        assert_approx(
            error.min_pillar_width,
            error.required_length + max(RectangularBeam.nominal_covering, 2.4),
            "l_b,nec plus the hooked end cover (cm)",
        )

    def test_hook_too_wide_for_the_web_raises(self) -> None:
        """An 8 cm web leaves 7.2 cm between the bars, less than the 8.8 cm φ8 hook"""
        calculator = _calculator(stirrup_inner_width=8.0)
        assert not calculator.hook_fits, "the hook does not fit"
        with pytest.raises(SkinAnchorageError) as info:
            calculator.run(_pillar(24.0), "P1", left=True)
        error = info.value
        assert not error.hooked, "only the straight bars were tried"
        assert_approx(
            error.min_pillar_width,
            error.required_length + RectangularBeam.nominal_covering,
            "straight l_b,nec plus the nominal cover (cm)",
        )

    def test_hook_fits_across_the_web(self) -> None:
        """D/2 + φ/2 + 8φ = 2 + 0.4 + 6.4 = 8.8 cm, rounded up to 9 cm, fits in 10 − 0.8 = 9.2 cm"""
        assert _calculator(stirrup_inner_width=10.0).hook_fits, "9 cm <= 9.2 cm"

    def test_hook_height_rounds_up_before_the_check(self) -> None:
        """The 8.8 cm hook would fit in 9.7 − 0.8 = 8.9 cm, but the 9 cm one does not"""
        assert not _calculator(stirrup_inner_width=9.7).hook_fits, "9 cm > 8.9 cm"
