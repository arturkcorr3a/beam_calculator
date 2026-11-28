"""Unit tests for src/calculators/anchorage_calculator.py — AnchorageCalculator."""

import types
from collections.abc import Iterator
from math import sqrt
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest

from src.calculators.anchorage_calculator import AnchorageCalculator
from src.calculators.anchorage_clamp_calculator import AnchorageClampCalculator
from src.config import APP_CONFIG
from src.errors import (
    AnchorageLengthError,
    EnginePreconditionError,
    HookDoesNotFitError,
)
from src.properties.concrete import Concrete
from src.properties.steel import Steel
from src.reinforcement.clamps import Clamps
from src.reinforcement.layer import Layer
from src.structural_elements.rebar import Rebar
from src.structural_elements.rectangular_beam import _BeamMeta  # pyright: ignore[reportPrivateUsage]
from src.structural_elements.support import Support
from tests.helpers import assert_approx

# ---------------------------------------------------------------------------
# Helpers / shared fixtures
# ---------------------------------------------------------------------------


_STUB_BEAM_LENGTH = 500.0  # cm
_STUB_CENTER = 250.0  # cm


def _make_layer(
    diameter_mm: float,
    good_adherence: bool,
    beam_height: float = 60.0,
) -> Layer:
    """Create a Layer with one real Rebar, then pin y_centroid_position so that
    has_good_adherence() returns the desired value.

    The good-adherence threshold for beam_height=60 is 60-30=30 cm.
    A y_centroid_position of 5 cm (< 30) → good; 55 cm (> 30) → poor.
    """
    bar = Rebar(diameter_mm=diameter_mm, steel=Steel.CA50)
    layer = Layer(bars=[bar], layer_index=0)
    # For beam_height=60 the threshold is max(0, 60-30)=30 cm
    layer.y_centroid_position = 5.0 if good_adherence else 55.0
    return layer


def _unstaggered(layer_index: int) -> None:
    """Report every layer of a stub reinforcement as unstaggered"""
    return None


def _make_reinforcement(
    layer: Layer,
    required_area: float,
    area: float,
    beam_height: float = 60.0,
    moment_zeros: tuple[float, ...] = (),
) -> types.SimpleNamespace:
    """Build a minimal reinforcement stub, centered on a 500 cm beam.

    Layers below mid-height are bottom bars; above it, top bars.
    """
    return types.SimpleNamespace(
        chosen_bars=[layer],
        is_bottom_reinforcement=layer.y_centroid_position < beam_height / 2,
        beam=types.SimpleNamespace(height=beam_height, length=_STUB_BEAM_LENGTH),
        required_area=required_area,
        area=area,
        center_position=_STUB_CENTER,
        moment_zeros=moment_zeros,
        span_moment=None,
        layer_moment_band=_unstaggered,
    )


@pytest.fixture(autouse=True)
def pinned_concrete(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the project concrete to C25 for every test in this module"""
    monkeypatch.setattr(APP_CONFIG, "pavement_concrete", Concrete.C25)


def _make_ac(
    layer: Layer,
    required_area: float,
    area: float,
    beam_height: float = 60.0,
    steel: Steel = Steel.CA50,
    moment_zeros: tuple[float, ...] = (),
) -> AnchorageCalculator:
    """Construct AnchorageCalculator with minimal stubs."""
    reinforcement = _make_reinforcement(
        layer, required_area, area, beam_height, moment_zeros
    )
    return AnchorageCalculator(
        moment_shift=28.0,
        steel=steel,
        layer_index=0,
        reinforcement=reinforcement,  # pyright: ignore[reportArgumentType]
        id="Test",
    )


@pytest.fixture
def layer_16mm_good() -> Layer:
    """Layer with one 16 mm CA50 bar in a good-adherence position."""
    return _make_layer(16.0, good_adherence=True)


@pytest.fixture
def layer_16mm_poor() -> Layer:
    """Layer with one 16 mm CA50 bar in a poor-adherence position."""
    return _make_layer(16.0, good_adherence=False)


@pytest.fixture
def ac(layer_16mm_good: Layer) -> AnchorageCalculator:
    """AnchorageCalculator with 16 mm CA50/C25 bar in good-adherence zone.

    required_area=area so the area-ratio factor equals 1.0.
    """
    return _make_ac(layer_16mm_good, required_area=2.0, area=2.0)


# ---------------------------------------------------------------------------
# TestAnchorageLengthStaticMethods
# ---------------------------------------------------------------------------


class TestAnchorageLengthStaticMethods:
    """The static methods give the same values as the calculator's properties."""

    def test_design_bond_strength_matches_property(
        self, ac: AnchorageCalculator
    ) -> None:
        assert_approx(
            AnchorageCalculator.design_bond_strength_for(
                16.0, Steel.CA50, good_adherence=True
            ),
            ac.design_bond_strength,
            "f_bd of a φ16 in a good zone (kN/cm²)",
        )

    def test_poor_zone_and_large_bar(self) -> None:
        expected = 2.25 * 0.7 * 0.92 * Concrete.C25.fctd  # η3 = (132 − 40)/100
        assert_approx(
            AnchorageCalculator.design_bond_strength_for(
                40.0, Steel.CA50, good_adherence=False
            ),
            expected,
            "f_bd of a φ40 in a poor zone (kN/cm²)",
        )

    def test_basic_length_matches_property(self, ac: AnchorageCalculator) -> None:
        assert_approx(
            AnchorageCalculator.basic_anchorage_length_for(
                16.0, Steel.CA50, ac.design_bond_strength
            ),
            ac.basic_anchorage_length,
            "l_b of a φ16 (cm)",
        )

    def test_basic_length_floor(self) -> None:
        assert_approx(
            AnchorageCalculator.basic_anchorage_length_for(
                16.0, Steel.CA50, bond_strength=100.0
            ),
            40.0,
            "A very high f_bd leaves the 25φ floor (cm)",
        )

    def test_minimum_length(self) -> None:
        assert_approx(
            AnchorageCalculator.min_anchorage_length_for(50.0, 16.0),
            16.0,
            "10φ = 16 cm > 0.3 × 50 cm",
        )
        assert_approx(
            AnchorageCalculator.min_anchorage_length_for(20.0, 6.3),
            10.0,
            "10 cm > 0.3 × 20 and 10φ",
        )


# ---------------------------------------------------------------------------
# TestAdherenceCoefficient
# ---------------------------------------------------------------------------


class TestAdherenceCoefficient:
    """Tests for the adherence coefficient (eta_2)."""

    def test_good_adherence(self, ac: AnchorageCalculator) -> None:
        """eta_2 = 1.0 for a bar in the good-adherence zone (dimensionless)."""
        assert ac.adherence_coefficient == 1.0, (
            "eta_2 should be 1.0 for good-adherence zone (dimensionless)"
        )

    def test_poor_adherence(self, layer_16mm_poor: Layer) -> None:
        """eta_2 = 0.7 for a bar in the poor-adherence zone (dimensionless)."""
        ac_poor = _make_ac(layer_16mm_poor, required_area=2.0, area=2.0)
        assert ac_poor.adherence_coefficient == 0.7, (
            "eta_2 should be 0.7 for poor-adherence zone (dimensionless)"
        )


# ---------------------------------------------------------------------------
# TestMaxDiameter
# ---------------------------------------------------------------------------


class TestMaxDiameter:
    """Tests for max_diameter (mm)."""

    def test_single_bar(self, ac: AnchorageCalculator) -> None:
        """max_diameter equals the only bar's diameter (mm)."""
        assert ac.max_diameter == 16.0, "max_diameter should be 16.0 mm"

    def test_multiple_bars(self) -> None:
        """max_diameter is the largest diameter in the layer (mm)."""
        bar_12 = Rebar(diameter_mm=12.5, steel=Steel.CA50)
        bar_20 = Rebar(diameter_mm=20.0, steel=Steel.CA50)
        layer = Layer(bars=[bar_12, bar_20], layer_index=0)
        layer.y_centroid_position = 5.0
        ac = _make_ac(layer, required_area=2.0, area=2.0)
        assert ac.max_diameter == 20.0, "max_diameter should be 20.0 mm"


# ---------------------------------------------------------------------------
# TestDiameterCoefficient
# ---------------------------------------------------------------------------


class TestDiameterCoefficient:
    """Tests for the diameter coefficient (eta_3)."""

    def test_capped_at_one_for_small_diameter(self, ac: AnchorageCalculator) -> None:
        """eta_3 = 1.0 when (132 - phi_mm) / 100 >= 1.0 (dimensionless)."""
        # phi=16 mm → (132-16)/100=1.16 → capped to 1.0
        assert ac.diameter_coefficient == 1.0, (
            "eta_3 should be capped at 1.0 for 16 mm bar (dimensionless)"
        )

    def test_below_one_for_large_diameter(self) -> None:
        """eta_3 < 1.0 for a large bar (dimensionless)."""
        # phi=40 mm → (132-40)/100=0.92; no available bar is above 32 mm, so the rule is tested directly
        assert_approx(
            AnchorageCalculator.diameter_coefficient_for(40.0),
            0.92,
            "eta_3 should be 0.92 for 40 mm bar (dimensionless)",
        )


# ---------------------------------------------------------------------------
# TestDesignBondStrength
# ---------------------------------------------------------------------------


class TestDesignBondStrength:
    """Tests for the design bond strength (f_bd) in kN/cm²."""

    def test_value_ca50_c25_good_adherence(self, ac: AnchorageCalculator) -> None:
        """f_bd = eta_1 * eta_2 * eta_3 * fctd for CA50/C25/16 mm/good adherence (kN/cm²).

        eta_1=2.25, eta_2=1.0, eta_3=1.0, fctd=0.12824819600075227
        """
        expected = 2.25 * 1.0 * 1.0 * Concrete.C25.fctd
        assert_approx(
            ac.design_bond_strength,
            expected,
            "f_bd for CA50/C25/16mm/good-adherence (kN/cm²)",
        )


# ---------------------------------------------------------------------------
# TestBasicAnchorageLength
# ---------------------------------------------------------------------------


class TestBasicAnchorageLength:
    """Tests for the basic anchorage length (l_b) in cm."""

    def test_computed_leg_dominates(self, ac: AnchorageCalculator) -> None:
        """l_b = (phi_cm/4) * (fyd / f_bd) dominates for CA50/C25/16 mm (cm)."""
        phi_cm = 16.0 / 10
        fyd = Steel.CA50.fyd
        f_bd = ac.design_bond_strength
        expected_computed = (phi_cm / 4) * (fyd / f_bd)
        expected_floor = 25 * phi_cm
        expected = max(expected_floor, expected_computed)
        assert_approx(
            ac.basic_anchorage_length,
            expected,
            "basic_anchorage_length for CA50/C25/16mm (cm)",
        )

    def test_floor_25_phi_wins(self) -> None:
        """l_b = 25*phi when (phi/4)*(fyd/f_bd) < 25*phi (cm).

        Achieved by injecting a fake steel with very high bond / very low fyd so the
        computed leg is smaller than 25*phi.
        """
        # Fake steel: bond_coefficient=100, fyd=0.1 → computed leg ≈ tiny
        # We patch the bond_coefficient and fyd on the Steel instance indirectly
        # by building a SimpleNamespace with fake steel attributes.
        fake_steel: Any = types.SimpleNamespace(
            bond_coefficient=100.0,
            fyd=0.1,
            fywk=50.0,
            fywd=43.5,
            available_sizes=[16.0],
        )
        layer = Layer(bars=[Rebar(diameter_mm=16.0, steel=Steel.CA50)], layer_index=0)
        layer.y_centroid_position = 5.0
        reinforcement = _make_reinforcement(layer, required_area=2.0, area=2.0)
        ac_fake = AnchorageCalculator(
            moment_shift=28.0,
            steel=fake_steel,
            layer_index=0,
            reinforcement=reinforcement,  # pyright: ignore[reportArgumentType]
            id="fake",
        )
        phi_cm = 16.0 / 10
        assert_approx(
            ac_fake.basic_anchorage_length,
            25 * phi_cm,
            "l_b should be 25*phi_cm when computed leg is smaller (cm)",
        )


# ---------------------------------------------------------------------------
# TestAnchorageAlphaCoefficient
# ---------------------------------------------------------------------------


class TestAnchorageAlphaCoefficient:
    """Tests for the anchorage alpha coefficient."""

    def test_no_hook(self, ac: AnchorageCalculator) -> None:
        """alpha = 1.0 when there is no hook (dimensionless)."""
        ac.left = True  # set direction before reading property
        # bar has left_hook_enabled=False by default
        assert ac.anchorage_alpha_coefficient == 1.0, (
            "alpha should be 1.0 without hook (dimensionless)"
        )

    def test_left_hook(self, ac: AnchorageCalculator) -> None:
        """alpha = 0.7 when bar has left hook enabled (dimensionless)."""
        ac.left = True
        ac.layer.bars[0].left_hook_enabled = True
        assert ac.anchorage_alpha_coefficient == 0.7, (
            "alpha should be 0.7 with left hook (dimensionless)"
        )

    def test_right_hook(self, ac: AnchorageCalculator) -> None:
        """alpha = 0.7 when bar has right hook enabled and left=False (dimensionless)."""
        ac.left = False
        ac.layer.bars[0].right_hook_enabled = True
        assert ac.anchorage_alpha_coefficient == 0.7, (
            "alpha should be 0.7 with right hook (dimensionless)"
        )


# ---------------------------------------------------------------------------
# TestMinAnchorageLength
# ---------------------------------------------------------------------------


class TestMinAnchorageLength:
    """Tests for min_anchorage_length (l_b_min) in cm."""

    def test_0_3_lb_leg_wins(self) -> None:
        """l_b_min = 0.3*l_b when 0.3*l_b > 10*phi and 0.3*l_b > 10 (cm)."""
        # Use 32 mm bar (the thickest available) so 10*phi_cm = 32 cm
        layer = _make_layer(32.0, good_adherence=True)
        ac = _make_ac(layer, required_area=2.0, area=2.0)
        l_b = ac.basic_anchorage_length
        expected = max(0.3 * l_b, 10 * (32.0 / 10), 10)
        assert_approx(
            ac.min_anchorage_length,
            expected,
            "l_b_min should be max(0.3*l_b, 10*phi, 10) (cm)",
        )

    def test_10_phi_leg_wins(self) -> None:
        """l_b_min = 10*phi when 10*phi is the largest of the three terms (cm)."""
        # Use 32mm bar: 10*3.2=32 cm; 0.3*l_b is also large but 10*phi wins for 32mm
        layer = _make_layer(32.0, good_adherence=True)
        ac_32 = _make_ac(layer, required_area=2.0, area=2.0)
        phi_cm = 32.0 / 10
        l_b = ac_32.basic_anchorage_length
        expected = max(0.3 * l_b, 10 * phi_cm, 10)
        assert_approx(ac_32.min_anchorage_length, expected, "l_b_min for 32mm bar (cm)")

    def test_absolute_10_wins(self) -> None:
        """l_b_min >= 10 cm always (cm)."""
        # 6.3 mm bar with tiny concrete: 10*0.63=6.3 < 10; absolute floor wins
        # But CA50 does not have sub-10mm bars; use the normal fixture and check floor
        ac_small = _make_ac(
            _make_layer(16.0, good_adherence=True), required_area=2.0, area=2.0
        )
        assert ac_small.min_anchorage_length >= 10.0, (
            "l_b_min must be at least 10 cm (cm)"
        )


# ---------------------------------------------------------------------------
# TestNecessaryAnchorageLength
# ---------------------------------------------------------------------------


class TestNecessaryAnchorageLength:
    """Tests for necessary_anchorage_length (l_b_nec) in cm."""

    def test_area_ratio_scaled(self, ac: AnchorageCalculator) -> None:
        """l_b_nec = alpha * l_b * (required_area / area) when area ratio < 1 (cm)."""
        # required_area=1.0, area=2.0 → ratio=0.5
        ac.left = True
        layer = _make_layer(16.0, good_adherence=True)
        ac_scaled = _make_ac(layer, required_area=1.0, area=2.0)
        ac_scaled.left = True
        l_b = ac_scaled.basic_anchorage_length
        l_b_min = ac_scaled.min_anchorage_length
        expected = max(1.0 * l_b * 0.5, l_b_min)
        assert_approx(
            ac_scaled.necessary_anchorage_length,
            expected,
            "l_b_nec with area ratio=0.5 (cm)",
        )

    def test_clamped_to_minimum(self, ac: AnchorageCalculator) -> None:
        """l_b_nec is at least l_b_min (cm)."""
        ac.left = True
        # required_area very small compared to area → ratio near 0 → clamped to l_b_min
        layer = _make_layer(16.0, good_adherence=True)
        ac_tiny = _make_ac(layer, required_area=0.001, area=100.0)
        ac_tiny.left = True
        assert_approx(
            ac_tiny.necessary_anchorage_length,
            ac_tiny.min_anchorage_length,
            "l_b_nec should be clamped to l_b_min when ratio is tiny (cm)",
        )


# ---------------------------------------------------------------------------
# TestTotalAnchorageLength
# ---------------------------------------------------------------------------


class TestTotalAnchorageLength:
    """Tests for total_anchorage_length (l_b_nec + a_l) in cm."""

    def test_adds_moment_shift(self, ac: AnchorageCalculator) -> None:
        """Total length is l_b_nec plus the moment shift a_l = 28 cm (cm)."""
        ac.left = True
        assert_approx(
            ac.total_anchorage_length,
            ac.necessary_anchorage_length + 28.0,
            "total anchorage length should be l_b_nec + a_l (cm)",
        )

    @pytest.mark.parametrize(
        ("left", "zero"), [(True, 100.0), (False, 400.0)], ids=["left", "right"]
    )
    def test_far_zero_governs(
        self, layer_16mm_good: Layer, left: bool, zero: float
    ) -> None:
        """A zero 150 cm away governs: 150 + 10φ + a_l (cm)."""
        ac = _make_ac(layer_16mm_good, 2.0, 2.0, moment_zeros=(zero,))
        ac.left = left
        assert_approx(
            ac.total_anchorage_length,
            150.0 + 10 * 1.6 + 28.0,
            "a far zero-moment point should govern over l_b,nec (cm)",
        )

    def test_near_zero_keeps_necessary_length(self, ac: AnchorageCalculator) -> None:
        """A zero 5 cm away gives 5 + 10φ < l_b,nec, so l_b,nec governs (cm)."""
        ac.reinforcement.moment_zeros = (245.0,)
        ac.left = True
        assert_approx(
            ac.total_anchorage_length,
            ac.necessary_anchorage_length + 28.0,
            "l_b,nec should govern over a near zero-moment point (cm)",
        )

    def test_uses_nearest_zero_on_the_anchored_side(
        self, layer_16mm_good: Layer
    ) -> None:
        """Only the nearest zero on the current side counts (cm)."""
        ac = _make_ac(
            layer_16mm_good, 2.0, 2.0, moment_zeros=(50.0, 100.0, 300.0, 450.0)
        )
        ac.left = True
        assert_approx(
            ac.length_past_cut_point,
            150.0 + 10 * 1.6,
            "left side should use the zero at 100 cm (cm)",
        )
        ac.left = False
        assert_approx(
            ac.length_past_cut_point,
            50.0 + 10 * 1.6,
            "right side should use the zero at 300 cm (cm)",
        )

    def test_ignores_zeros_at_beam_ends(self, layer_16mm_good: Layer) -> None:
        """Zeros at x = 0 and x = L are skipped, leaving l_b,nec + a_l (cm)."""
        ac = _make_ac(layer_16mm_good, 2.0, 2.0, moment_zeros=(0.0, _STUB_BEAM_LENGTH))
        for left in (True, False):
            ac.left = left
            assert ac.length_past_cut_point == 0.0, (
                f"end zeros should be ignored (left={left})"
            )


# ---------------------------------------------------------------------------
# TestGetAdjustedAvailableSpaceForHooks
# ---------------------------------------------------------------------------


class TestGetAdjustedAvailableSpaceForHooks:
    """Tests for get_adjusted_available_space_for_hooks() in cm."""

    def test_reduces_when_hook_cover_exceeds_nominal(
        self, ac: AnchorageCalculator
    ) -> None:
        """Space reduces when 3*phi > nominal_covering (cm)."""
        # phi=16mm → 3*phi=4.8 cm; set nominal_covering=3 cm so hook cover > nominal
        with patch.object(
            _BeamMeta, "nominal_covering", new_callable=PropertyMock
        ) as mock_cov:
            mock_cov.return_value = 3.0
            adjusted = ac.get_adjusted_available_space_for_hooks(100.0)
            # space + cover - max(cover, 3*phi) = 100+3-max(3,4.8) = 100+3-4.8 = 98.2
            assert_approx(adjusted, 98.2, "adjusted space with 16mm bar (cm)")

    def test_no_change_when_nominal_dominates(self) -> None:
        """Space unchanged when nominal_covering >= 3*phi (cm)."""
        # phi=8mm → 3*phi=2.4 cm; nominal=3 → max(3,2.4)=3 → space+3-3 = space unchanged
        layer_8 = _make_layer(8.0, good_adherence=True)
        ac_8 = _make_ac(layer_8, required_area=2.0, area=2.0)
        with patch.object(
            _BeamMeta, "nominal_covering", new_callable=PropertyMock
        ) as mock_cov:
            mock_cov.return_value = 3.0
            adjusted = ac_8.get_adjusted_available_space_for_hooks(100.0)
            assert_approx(adjusted, 100.0, "adjusted space should be unchanged (cm)")


# ---------------------------------------------------------------------------
# TestCheckHookFits
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestCheckHookFits:
    """Tests for check_hook_fits(): hook height D/2 + φ/2 + 8φ against the room in the section (cm)."""

    def test_bottom_layer_fits(self, ac: AnchorageCalculator) -> None:
        """Bottom φ16 at y = 5 cm, h = 60: room 60 - 5 - 3 = 52 >= 17.6 cm"""
        ac.check_hook_fits()

    def test_bottom_layer_too_short_raises(self, layer_16mm_good: Layer) -> None:
        """Bottom φ16 at y = 5 cm, h = 20: room 20 - 5 - 3 = 12 < 17.6 cm"""
        ac = _make_ac(layer_16mm_good, required_area=2.0, area=2.0, beam_height=20.0)
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.check_hook_fits()

    def test_top_layer_fits(self, layer_16mm_poor: Layer) -> None:
        """Top φ16 at y = 55 cm: room 55 - 3 = 52 >= 17.6 cm"""
        ac = _make_ac(layer_16mm_poor, required_area=2.0, area=2.0)
        ac.check_hook_fits()

    def test_top_layer_too_short_raises(self) -> None:
        """Top φ16 at y = 15 cm, h = 20: room 15 - 3 = 12 < 17.6 cm"""
        layer = _make_layer(16.0, good_adherence=True)
        layer.y_centroid_position = 15.0
        ac = _make_ac(layer, required_area=2.0, area=2.0, beam_height=20.0)
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.check_hook_fits()

    def test_tallest_bar_governs(self) -> None:
        """φ10 (11 cm) would fit; φ20 (25 cm) does not in 30 - 5 - 3 = 22 cm"""
        bars = [
            Rebar(diameter_mm=10, steel=Steel.CA50),
            Rebar(diameter_mm=20, steel=Steel.CA50),
        ]
        layer = Layer(bars=bars, layer_index=0)
        layer.y_centroid_position = 5.0
        ac = _make_ac(layer, required_area=2.0, area=2.0, beam_height=30.0)
        with pytest.raises(
            HookDoesNotFitError, match="Hook height: 25.00 cm"
        ) as raised:
            ac.check_hook_fits()
        assert_approx(raised.value.hook_height, 25.0, "tallest hook (cm)")
        assert_approx(raised.value.room, 22.0, "room in the section (cm)")


# ---------------------------------------------------------------------------
# TestRun
# ---------------------------------------------------------------------------


class TestRun:
    """Tests for run() — the public entry point."""

    def test_passes_without_hooks(self, layer_16mm_good: Layer) -> None:
        """run() completes without hooks when available space >= l_b_nec (cm)."""
        ac = _make_ac(layer_16mm_good, required_area=2.0, area=2.0)
        with patch.object(
            _BeamMeta, "nominal_covering", new_callable=PropertyMock
        ) as mock_cov:
            mock_cov.return_value = 3.0
            # Peek with left=True so anchorage_alpha_coefficient can be evaluated
            ac.left = True
            total_length = ac.total_anchorage_length  # peek at the value
            # Provide more than enough space; no hooks should be enabled
            ac.run(available_space=total_length + 50.0, left=True)
        # After a successful run, all bars should have no left hook
        for bar in layer_16mm_good.bars:
            assert not bar.left_hook_enabled, (
                "Bars should NOT have hooks when space is sufficient (cm)"
            )
            assert_approx(
                bar.left_length,
                total_length,
                "Bar left length should be l_b_nec + a_l (cm)",
            )

    def test_passes_with_hooks_on_retry(self, layer_16mm_good: Layer) -> None:
        """run() succeeds with hooks when space without hooks is too small (cm)."""
        ac = _make_ac(layer_16mm_good, required_area=2.0, area=2.0)
        with patch.object(
            _BeamMeta, "nominal_covering", new_callable=PropertyMock
        ) as mock_cov:
            mock_cov.return_value = 3.0
            # Gather the l_b_nec values to set the tight-but-sufficient space
            ac_probe = _make_ac(
                _make_layer(16.0, good_adherence=True), required_area=2.0, area=2.0
            )
            # Must set left before reading necessary_anchorage_length
            ac_probe.left = True
            l_b_nec_no_hook = ac_probe.necessary_anchorage_length  # alpha=1.0
            # set space so that it's between l_b_nec_with_hook and l_b_nec_no_hook
            # alpha with hook = 0.7 → l_b_nec_with_hook = 0.7 * l_b_nec_no_hook (approx)
            l_b_nec_with_hook = 0.7 * l_b_nec_no_hook
            # Both totals add the moment shift a_l on top of l_b_nec
            moment_shift = ac_probe.moment_shift
            # Space is just above the with-hook total (adjusted) but below the no-hook total
            # The adjusted space for hooks = space + 3 - max(3, 4.8) = space - 1.8
            # So we need: (space - 1.8) >= l_b_nec_with_hook + a_l
            # and space < l_b_nec_no_hook + a_l
            space = (
                l_b_nec_with_hook + moment_shift + 2.0
            )  # still fits after adjustment
            ac.run(available_space=space, left=True)
        # After run-with-hooks, left_hook_enabled should be True for all bars
        for bar in layer_16mm_good.bars:
            assert bar.left_hook_enabled, (
                "Bars should have left hooks when hooks path was taken (dimensionless)"
            )

    def test_raises_when_no_space_even_with_hooks(self) -> None:
        """run() raises ValueError when space is too small even with hooks (cm)."""
        layer = _make_layer(16.0, good_adherence=True)
        ac = _make_ac(layer, required_area=2.0, area=2.0)
        with patch.object(
            _BeamMeta, "nominal_covering", new_callable=PropertyMock
        ) as mock_cov:
            mock_cov.return_value = 3.0
            with pytest.raises(AnchorageLengthError, match="even with hooks"):
                ac.run(available_space=1.0, left=True)

    @pytest.mark.usefixtures("nominal_covering_3cm", "tall_hooks")
    def test_raises_when_needed_hooks_do_not_fit(self, ac: AnchorageCalculator) -> None:
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.run(available_space=1.0, left=True)

    @pytest.mark.usefixtures("nominal_covering_3cm", "tall_hooks")
    def test_straight_bars_skip_hook_check(
        self, ac: AnchorageCalculator, layer_16mm_good: Layer
    ) -> None:
        ac.run(available_space=200.0, left=True)
        for bar in layer_16mm_good.bars:
            assert not bar.left_hook_enabled, "Straight bars need no hook check"


# ---------------------------------------------------------------------------
# TestClampFallback
# ---------------------------------------------------------------------------

_BEAM_LENGTH = 500.0  # cm
_CLAMP_CENTER = 30.0  # cm, 20 cm from the left support's inner face
_TIGHT_SPACE = 37.0  # cm, to the left end (-10 + 3 cm cover); too short for a 16 mm bar even with hooks
_EFFECTIVE_COVERING = 2.5  # cm
_STIRRUP_INNER_WIDTH = 15.0  # cm


def _always_fits(diameter_mm: float, quantity: int) -> bool:
    """Let every clamp arrangement fit in the stub's section"""
    return True


def _make_clamp_ac(
    layer: Layer,
    supports: list[Support],
    effective_depth: float | None = 40.0,
    center: float = _CLAMP_CENTER,
    support_shears: tuple[float, float] | None = None,
) -> AnchorageCalculator:
    """Construct an AnchorageCalculator whose reinforcement stub can build clamps

    The design shear is 100 kN at every support unless ``support_shears`` gives one per support (kN).
    """

    def support_design_shear(support_index: int) -> float:
        return 100.0 if support_shears is None else support_shears[support_index]

    reinforcement = types.SimpleNamespace(
        chosen_bars=[layer],
        is_bottom_reinforcement=True,
        beam=types.SimpleNamespace(
            height=60.0, length=_BEAM_LENGTH, label="V1", supports=supports
        ),
        required_area=2.0,
        area=2.0,
        center_position=center,
        moment_zeros=(),
        span_moment=None,
        layer_moment_band=_unstaggered,
        effective_depth=effective_depth,
        stress_block_depth=None,
        design_shear=100.0,
        support_design_shear=support_design_shear,
        stirrup_inner_width=_STIRRUP_INNER_WIDTH,
        effective_covering=lambda: _EFFECTIVE_COVERING,
        clamps_fit=_always_fits,
    )
    return AnchorageCalculator(
        moment_shift=28.0,
        steel=Steel.CA50,
        layer_index=0,
        reinforcement=reinforcement,  # pyright: ignore[reportArgumentType]
        id="Test",
    )


@pytest.fixture
def wide_supports() -> list[Support]:
    """Return 20 cm-wide end supports, and a 15 cm-wide one at the right end"""
    return [Support(0.0, -10.0, 10.0), Support(_BEAM_LENGTH, 495.0, 510.0)]


@pytest.fixture
def nominal_covering_3cm() -> Iterator[None]:
    """Pin the nominal covering to 3 cm while the test runs"""
    with patch.object(
        _BeamMeta, "nominal_covering", new_callable=PropertyMock
    ) as mock_cov:
        mock_cov.return_value = 3.0
        yield


@pytest.fixture
def tall_hooks() -> Iterator[None]:
    """Make every bar's hook 100 cm tall, so it never fits in a 60 cm section"""
    with patch.object(Rebar, "hook_height", new_callable=PropertyMock) as mock_height:
        mock_height.return_value = 100.0
        yield


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestClampFallback:
    """Tests for run() anchoring bars that run past an extremity support's outer face inside it."""

    def test_clamps_not_allowed_still_raises(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        with pytest.raises(
            AnchorageLengthError, match="for anchorage - even with hooks"
        ):
            ac.run(available_space=_TIGHT_SPACE, left=True)
        assert layer_16mm_good.left_clamps is None, "No clamps without allow_clamp"

    def test_returns_clamps_and_sets_them_on_layer(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        clamps = ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        assert isinstance(clamps, Clamps), "run() should return the clamps"
        assert layer_16mm_good.left_clamps is clamps, "Clamps stored on the left"
        assert layer_16mm_good.right_clamps is None, "Right side untouched"
        assert_approx(
            clamps.width, _STIRRUP_INNER_WIDTH, "Clamp width = stirrup inner width"
        )

    def test_bars_hooked_over_whole_adjusted_room(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        """Bars take the face distance plus the hook-adjusted room: 20 + 17.5 + 3 - max(3, 4.8) = 35.7 cm"""
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        for bar in layer_16mm_good.bars:
            assert bar.left_hook_enabled, "Clamped bars keep their hooks"
            assert_approx(bar.left_length, 35.7, "Face distance + room (cm)")

    def test_bars_that_fit_inside_support_take_no_clamps(
        self, layer_16mm_good: Layer
    ) -> None:
        """Support -30..30, section at 40: 67 cm to the end falls short of a_l + 42.19 cm, but the hooked 42.19 cm fit in the support's 55.7 cm

        The bars run past the outer face, so they reach the support and anchor inside it (NBR 6118 - 18.3.2.4.1); no clamps.
        """
        supports = [Support(0.0, -30.0, 30.0), Support(_BEAM_LENGTH, 495.0, 510.0)]
        ac = _make_clamp_ac(layer_16mm_good, supports, center=40.0)
        clamps = ac.run(available_space=67.0, left=True, allow_clamp=True)
        assert clamps is None, "No clamps when the bars fit inside the support"
        assert layer_16mm_good.left_clamps is None, "No clamps set on the layer"
        for bar in layer_16mm_good.bars:
            assert bar.left_hook_enabled, "Bars need hooks to fit"
            assert_approx(bar.left_length, 10.0 + 55.7, "Face distance + room (cm)")

    def test_no_clamps_when_bars_anchor(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        clamps = ac.run(available_space=200.0, left=True, allow_clamp=True)
        assert clamps is None, "No clamps when straight bars fit"
        assert layer_16mm_good.left_clamps is None, "No clamps set on the layer"

    def test_chooses_clamps_for_required_area(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        """A_sc = 1.01 cm², just over one 8 mm clamp (1.005 cm²), is best met by two 6.3 mm clamps (1.25 cm²)"""
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        clamps = ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        assert clamps is not None, "Clamps should be chosen"
        assert clamps.diameter == 6.3, "Clamp diameter (mm)"
        assert clamps.quantity == 2, "Number of clamps"

    def test_clamps_get_hooked_length_inside_support(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        """Clamps get the hooked bars' length: 17.5 + 3 - max(3, 4.8) = 15.7 cm"""
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        with patch.object(
            AnchorageCalculator,
            "_build_clamp_calculator",
            autospec=True,
            side_effect=AnchorageCalculator._build_clamp_calculator,  # pyright: ignore[reportPrivateUsage]
        ) as build:
            ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        _, support_index, available_length, _ = build.call_args.args
        assert support_index == 0, "Clamps sit in the left end support"
        assert_approx(available_length, 15.7, "Hook-adjusted length (cm)")

    def test_reuses_side_clamps_with_enough_area(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        """Another layer's 10 mm clamp (1.57 cm²) covers A_sc = 1.01 cm² and is reused"""
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        other_layer = Layer([Rebar(diameter_mm=16, steel=Steel.CA50)], 1)
        existing = Clamps(diameter=10, quantity=1, width=15.0, length=50.0)
        other_layer.set_clamps(True, existing)
        ac.reinforcement.chosen_bars = (layer_16mm_good, other_layer)
        clamps = ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        assert clamps is existing, "The side's clamps should be reused"
        assert layer_16mm_good.left_clamps is existing, "Layer shares the clamps"

    def test_replaces_short_side_clamps_on_every_layer(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        """Another layer's 6.3 mm clamp (0.62 cm²) is short of 1.01 cm²; both layers get the new choice"""
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        other_layer = Layer([Rebar(diameter_mm=16, steel=Steel.CA50)], 1)
        existing = Clamps(diameter=6.3, quantity=1, width=15.0, length=50.0)
        other_layer.set_clamps(True, existing)
        ac.reinforcement.chosen_bars = (layer_16mm_good, other_layer)
        clamps = ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        assert clamps is not existing, "Short clamps should be replaced"
        assert layer_16mm_good.left_clamps is clamps, "Current layer gets the clamps"
        assert other_layer.left_clamps is clamps, "Other layer gets the new clamps"
        assert other_layer.right_clamps is None, "Right side untouched"

    @pytest.mark.usefixtures("tall_hooks")
    def test_hooks_that_do_not_fit_block_clamps(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        ac = _make_clamp_ac(layer_16mm_good, wide_supports)
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)
        assert layer_16mm_good.left_clamps is None, "No clamps without hooks"

    def test_zero_width_support_raises(self, layer_16mm_good: Layer) -> None:
        supports = [Support(0.0, 0.0, 0.0), Support(_BEAM_LENGTH, 500.0, 500.0)]
        ac = _make_clamp_ac(layer_16mm_good, supports)
        with pytest.raises(AnchorageLengthError, match="No length inside the support"):
            ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)

    def test_interior_support_raises(self, layer_16mm_good: Layer) -> None:
        supports = [Support(50.0, 40.0, 60.0), Support(_BEAM_LENGTH, 495.0, 510.0)]
        ac = _make_clamp_ac(layer_16mm_good, supports)
        with pytest.raises(
            AnchorageLengthError, match="for anchorage - even with hooks"
        ):
            ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)

    @pytest.mark.parametrize(("left", "expected"), [(True, 60.0), (False, 90.0)])
    def test_clamps_use_the_supports_shear(
        self,
        layer_16mm_good: Layer,
        wide_supports: list[Support],
        left: bool,
        expected: float,
    ) -> None:
        """R_sd takes V_Sd at the support the clamps sit in, not the span's 100 kN"""
        ac = _make_clamp_ac(layer_16mm_good, wide_supports, support_shears=(60.0, 90.0))
        with patch(
            "src.calculators.anchorage_calculator.AnchorageClampCalculator",
            wraps=AnchorageClampCalculator,
        ) as calculator:
            ac.run(available_space=_TIGHT_SPACE, left=left, allow_clamp=True)
        assert_approx(
            calculator.call_args.kwargs["design_shear"], expected, "V_Sd (kN)"
        )

    def test_missing_effective_depth_raises(
        self, layer_16mm_good: Layer, wide_supports: list[Support]
    ) -> None:
        ac = _make_clamp_ac(layer_16mm_good, wide_supports, effective_depth=None)
        with pytest.raises(
            EnginePreconditionError, match="Effective depth and design shear"
        ):
            ac.run(available_space=_TIGHT_SPACE, left=True, allow_clamp=True)


# ---------------------------------------------------------------------------
# Support anchorage (NBR 6118 - Sections 18.3.2.3.1, 18.3.2.4 and 18.3.2.4.1)
# ---------------------------------------------------------------------------

_SUPPORT_BEAM_LENGTH = 600.0  # cm
_INNER_SUPPORT = Support(300.0, 290.0, 310.0)
_RIGHT_SUPPORT = Support(_SUPPORT_BEAM_LENGTH, 590.0, 610.0)
_SUPPORT_EFFECTIVE_DEPTH = 40.0  # cm
_SUPPORT_STRESS_BLOCK_DEPTH = 8.0  # cm
# kN; F_sd / f_yd = (28 / 40) 150 / 43.48 = 2.41 cm² is above A_s,ef = 2 cm², so
# the outer supports anchor the whole area unless a test gives a smaller V_Sd
_SUPPORT_DESIGN_SHEAR = 150.0
_SUPPORT_SPAN_MOMENT = 50.0  # kN.m


def _make_support_ac(
    layer: Layer,
    center: float,
    *,
    left_support: Support | None = None,
    support_moments: tuple[float, float, float] = (0.0, 0.0, 0.0),
    span_moment: float | None = _SUPPORT_SPAN_MOMENT,
    required_area: float = 2.0,
    area: float = 2.0,
    support_shears: tuple[float, float, float] | None = None,
) -> AnchorageCalculator:
    """Construct an AnchorageCalculator on a two-span 600 cm beam (a_l = 28 cm)

    The supports are the outer left one (20 cm wide by default), an inner one at
    300 cm (290-310) and the outer right one (590-610). The design shear is
    _SUPPORT_DESIGN_SHEAR at every support unless ``support_shears`` gives one per
    support (kN).
    """

    def support_design_shear(support_index: int) -> float:
        if support_shears is None:
            return _SUPPORT_DESIGN_SHEAR
        return support_shears[support_index]

    supports = [
        left_support or Support(0.0, -10.0, 10.0),
        _INNER_SUPPORT,
        _RIGHT_SUPPORT,
    ]
    reinforcement = types.SimpleNamespace(
        chosen_bars=[layer],
        is_bottom_reinforcement=True,
        beam=types.SimpleNamespace(
            height=60.0, length=_SUPPORT_BEAM_LENGTH, label="V1", supports=supports
        ),
        required_area=required_area,
        area=area,
        center_position=center,
        moment_zeros=(),
        span_moment=span_moment,
        layer_moment_band=_unstaggered,
        support_moment=support_moments.__getitem__,
        effective_depth=_SUPPORT_EFFECTIVE_DEPTH,
        stress_block_depth=_SUPPORT_STRESS_BLOCK_DEPTH,
        design_shear=_SUPPORT_DESIGN_SHEAR,
        support_design_shear=support_design_shear,
        stirrup_inner_width=_STIRRUP_INNER_WIDTH,
        effective_covering=lambda: _EFFECTIVE_COVERING,
        clamps_fit=_always_fits,
    )
    return AnchorageCalculator(
        moment_shift=28.0,
        steel=Steel.CA50,
        layer_index=0,
        reinforcement=reinforcement,  # pyright: ignore[reportArgumentType]
        id="Test",
    )


def _reached(ac: AnchorageCalculator, left: bool) -> int | None:
    """Return the support index the shifted point reaches on one side"""
    ac.left = left
    return ac._reached_support_index  # pyright: ignore[reportPrivateUsage]


class TestReachedSupport:
    """Tests for the trigger: A = center ∓ a_l (28 cm) on or past an inner face."""

    def test_left_short_of_face(self, layer_16mm_good: Layer) -> None:
        """A = 41 - 28 = 13 cm, short of the face at 10 cm"""
        ac = _make_support_ac(layer_16mm_good, 41.0)
        assert _reached(ac, left=True) is None, "A short of the face: no trigger"

    def test_left_on_face(self, layer_16mm_good: Layer) -> None:
        """A = 38 - 28 = 10 cm, on the face at 10 cm"""
        ac = _make_support_ac(layer_16mm_good, 38.0)
        assert _reached(ac, left=True) == 0, "A on the face reaches the support"

    def test_left_past_face(self, layer_16mm_good: Layer) -> None:
        """A = 30 - 28 = 2 cm, past the face at 10 cm"""
        ac = _make_support_ac(layer_16mm_good, 30.0)
        assert _reached(ac, left=True) == 0, "A past the face reaches the support"

    def test_right_reaches_inner_support(self, layer_16mm_good: Layer) -> None:
        """A = 262 + 28 = 290 cm, on the inner support's left face"""
        ac = _make_support_ac(layer_16mm_good, 262.0)
        assert _reached(ac, left=False) == 1, "A reaches the inner support"

    def test_right_short_of_inner_support(self, layer_16mm_good: Layer) -> None:
        """A = 261 + 28 = 289 cm, short of the face at 290 cm"""
        ac = _make_support_ac(layer_16mm_good, 261.0)
        assert _reached(ac, left=False) is None, "A short of the face: no trigger"

    def test_left_reaches_inner_support(self, layer_16mm_good: Layer) -> None:
        """A = 330 - 28 = 302 cm, inside the inner support (290-310)"""
        ac = _make_support_ac(layer_16mm_good, 330.0)
        assert _reached(ac, left=True) == 1, "A reaches the inner support"

    def test_only_positive_moment_bars(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 30.0, span_moment=None)
        assert _reached(ac, left=True) is None, (
            "Bars without a span moment are never checked"
        )


class TestOuterSupportAnchorageLength:
    """Tests for max(l_b,nec, r + 5.5φ, 6 cm) past the inner face (cm)."""

    def test_hook_radius_leg(self, layer_16mm_good: Layer) -> None:
        """16 mm CA50: r = 5φ / 2 = 4 cm, so r + 5.5φ = 4 + 8.8 = 12.8 cm"""
        ac = _make_support_ac(layer_16mm_good, 30.0)
        ac.left = True
        with patch.object(
            AnchorageCalculator, "outer_support_necessary_length", return_value=5.0
        ):
            assert_approx(
                ac.outer_support_anchorage_length(0), 12.8, "r + 5.5φ governs (cm)"
            )

    def test_absolute_minimum_leg(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 30.0)
        ac.left = True
        with (
            patch.object(
                AnchorageCalculator, "outer_support_necessary_length", return_value=1.0
            ),
            patch.object(Steel, "bend_pin_diameter", return_value=0.0),
            patch.object(
                AnchorageCalculator,
                "max_diameter",
                new_callable=PropertyMock,
                return_value=1.0,
            ),
        ):
            assert_approx(
                ac.outer_support_anchorage_length(0), 6.0, "6 cm governs (cm)"
            )

    def test_necessary_length_leg(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 30.0)
        ac.left = True
        assert_approx(
            ac.outer_support_anchorage_length(0),
            ac.outer_support_necessary_length(0),
            "l_b,nec governs for a straight 16 mm bar (cm)",
        )


class TestOuterSupportNecessaryLength:
    """Tests for l_b,nec inside an outer support, with A_s,calc for the support (NBR 6118 18.3.2.4)."""

    @staticmethod
    def _length_for(ac: AnchorageCalculator, calculated_area: float) -> float:
        """Straight-bar l_b,nec for an A_s,calc on the layer's A_s,ef = 2.01 cm² (one φ16) (cm)"""
        return max(
            ac.basic_anchorage_length * calculated_area / ac.layer.area,
            ac.min_anchorage_length,
        )

    def test_force_governs(self, layer_16mm_good: Layer) -> None:
        """V_Sd = 80 kN: F_sd / f_yd = (28 / 40) 80 / 43.48 = 1.29 cm² > 2 / 3 cm²"""
        ac = _make_support_ac(layer_16mm_good, 30.0, support_shears=(80.0, 0.0, 0.0))
        ac.left = True
        expected = self._length_for(ac, 0.7 * 80.0 / Steel.CA50.fyd)  # cm
        assert_approx(
            ac.outer_support_necessary_length(0), expected, "F_sd / f_yd (cm)"
        )

    def test_uses_the_supports_own_shear(self, layer_16mm_good: Layer) -> None:
        """The right support's V_Sd = 80 kN, not the left one's 150 kN"""
        ac = _make_support_ac(layer_16mm_good, 570.0, support_shears=(150.0, 0.0, 80.0))
        ac.left = False
        expected = self._length_for(ac, 0.7 * 80.0 / Steel.CA50.fyd)  # cm
        assert_approx(
            ac.outer_support_necessary_length(2), expected, "V_Sd at support 2 (cm)"
        )

    def test_span_share_governs(self, layer_16mm_good: Layer) -> None:
        """V_Sd = 10 kN: F_sd / f_yd = 0.16 cm² < A_s,vão / 3 = 0.67 cm²"""
        ac = _make_support_ac(layer_16mm_good, 30.0, support_shears=(10.0, 0.0, 0.0))
        ac.left = True
        expected = self._length_for(ac, 2.0 / 3)  # cm
        assert_approx(
            ac.outer_support_necessary_length(0), expected, "A_s,vão / 3 (cm)"
        )

    def test_uses_the_layers_own_area(self, layer_16mm_good: Layer) -> None:
        """6 cm² of bars, 2.01 cm² in this layer: it anchors F_sd / f_yd = 1.29 cm² alone"""
        ac = _make_support_ac(
            layer_16mm_good,
            30.0,
            required_area=3.0,
            area=6.0,
            support_shears=(80.0, 0.0, 0.0),
        )
        ac.left = True
        expected = self._length_for(ac, 0.7 * 80.0 / Steel.CA50.fyd)  # cm
        assert_approx(
            ac.outer_support_necessary_length(0), expected, "A_s,ef of the layer (cm)"
        )

    def test_capped_at_the_bars_area(self, layer_16mm_good: Layer) -> None:
        """F_sd / f_yd = 2.41 cm² is above A_s,ef = 2.01 cm², so the bars anchor their whole area"""
        ac = _make_support_ac(layer_16mm_good, 30.0)
        ac.left = True
        assert_approx(
            ac.outer_support_necessary_length(0),
            ac.basic_anchorage_length,
            "A_s,calc = A_s,ef (cm)",
        )

    def test_without_span_moment_uses_required_area(
        self, layer_16mm_good: Layer
    ) -> None:
        """Bars sized for the support itself anchor their required area"""
        ac = _make_support_ac(
            layer_16mm_good,
            30.0,
            span_moment=None,
            required_area=1.0,
            support_shears=(80.0, 0.0, 0.0),
        )
        ac.left = True
        assert_approx(
            ac.outer_support_necessary_length(0),
            ac.necessary_anchorage_length,
            "Section's l_b,nec (cm)",
        )

    def test_section_length_keeps_the_required_area(
        self, layer_16mm_good: Layer
    ) -> None:
        """A small V_Sd does not shorten the span's own l_b,nec"""
        ac = _make_support_ac(layer_16mm_good, 30.0, support_shears=(10.0, 0.0, 0.0))
        ac.left = True
        assert_approx(
            ac.necessary_anchorage_length,
            ac.basic_anchorage_length,
            "A_s,nec / A_s,ef = 1 (cm)",
        )


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestRunOuterSupport:
    """Tests for run() anchoring inside an outer support, from its inner face."""

    def test_straight_bars_fit(self, layer_16mm_good: Layer) -> None:
        """Support -40..40: room 77.5 cm; face 10 cm from the section at 50 cm"""
        ac = _make_support_ac(
            layer_16mm_good, 50.0, left_support=Support(0.0, -40.0, 40.0)
        )
        clamps = ac.run(available_space=47.0, left=True, allow_clamp=True)
        ac.left = True
        expected = 10.0 + ac.outer_support_anchorage_length(0)  # cm
        assert clamps is None, "No clamps when straight bars fit"
        for bar in layer_16mm_good.bars:
            assert not bar.left_hook_enabled, "Straight bars fit without hooks"
            assert_approx(bar.left_length, expected, "Face distance + past face (cm)")

    def test_hooked_bars_fit(self, layer_16mm_good: Layer) -> None:
        """Support -26.25..26.25: room 50 cm, 48.2 cm with the hook cover"""
        ac = _make_support_ac(
            layer_16mm_good, 40.0, left_support=Support(0.0, -26.25, 26.25)
        )
        clamps = ac.run(available_space=37.0, left=True)
        ac.left = True  # hooks are on, so the length is the hooked one
        expected = 13.75 + 48.2  # cm, face distance + room with the hook cover
        assert clamps is None, "No clamps when hooked bars fit"
        for bar in layer_16mm_good.bars:
            assert bar.left_hook_enabled, "Bars need hooks to fit"
            assert_approx(bar.left_length, expected, "Face distance + room (cm)")

    def test_small_shear_lets_straight_bars_fit(self, layer_16mm_good: Layer) -> None:
        """Room 50 cm: l_b = 53.4 cm needs hooks, but (28 / 40) 80 / 43.48 = 1.29 cm² of 2 cm² needs 34.4 cm"""
        ac = _make_support_ac(
            layer_16mm_good,
            40.0,
            left_support=Support(0.0, -26.25, 26.25),
            support_shears=(80.0, 0.0, 0.0),
        )
        clamps = ac.run(available_space=37.0, left=True, allow_clamp=True)
        necessary = ac.outer_support_necessary_length(0)  # cm
        assert clamps is None, "No clamps"
        for bar in layer_16mm_good.bars:
            assert not bar.left_hook_enabled, "Straight bars fit"
            assert_approx(
                bar.left_length, 13.75 + necessary, "Face distance + l_b,nec (cm)"
            )
        assert_approx(
            ac.summaries[0].necessary_length, necessary, "Summary keeps the support's"
        )

    def test_clamps_complete_anchorage(self, layer_16mm_good: Layer) -> None:
        """Support -10..10: room 17.5 cm, 15.7 cm with the hook cover"""
        ac = _make_support_ac(layer_16mm_good, 30.0)
        clamps = ac.run(available_space=27.0, left=True, allow_clamp=True)
        assert isinstance(clamps, Clamps), "run() should return the clamps"
        assert layer_16mm_good.left_clamps is clamps, "Clamps stored on the left"
        for bar in layer_16mm_good.bars:
            assert bar.left_hook_enabled, "Clamped bars keep their hooks"
            assert_approx(bar.left_length, 20.0 + 15.7, "Face distance + room (cm)")

    def test_clamps_get_hooked_length_inside_support(
        self, layer_16mm_good: Layer
    ) -> None:
        """Support -22.75..22.75: room 43 cm holds the hooked 42.19 cm, but 41.2 cm with the hook cover does not

        The clamps must compare the hooked bars' 41.2 cm, not the room, with the length needed, so A_sc stays positive.
        """
        ac = _make_support_ac(
            layer_16mm_good, 40.0, left_support=Support(0.0, -22.75, 22.75)
        )
        with patch.object(
            AnchorageCalculator,
            "_build_clamp_calculator",
            autospec=True,
            side_effect=AnchorageCalculator._build_clamp_calculator,  # pyright: ignore[reportPrivateUsage]
        ) as build:
            clamps = ac.run(available_space=37.0, left=True, allow_clamp=True)
        _, _, available_length, necessary_length = build.call_args.args
        assert_approx(available_length, 41.2, "Hook-adjusted room (cm)")
        assert_approx(
            necessary_length, 42.19, "Hooked length past the face (cm)", abs_tol=0.01
        )
        assert isinstance(clamps, Clamps), "Clamps complete the anchorage"
        for bar in layer_16mm_good.bars:
            assert_approx(bar.left_length, 17.25 + 41.2, "Face distance + space (cm)")

    @pytest.mark.usefixtures("tall_hooks")
    def test_straight_bars_skip_hook_check(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(
            layer_16mm_good, 50.0, left_support=Support(0.0, -40.0, 40.0)
        )
        ac.run(available_space=47.0, left=True, allow_clamp=True)
        for bar in layer_16mm_good.bars:
            assert not bar.left_hook_enabled, "Straight bars need no hook check"

    @pytest.mark.usefixtures("tall_hooks")
    def test_hooks_that_do_not_fit_raise(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 30.0)
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.run(available_space=27.0, left=True, allow_clamp=True)
        assert layer_16mm_good.left_clamps is None, "No clamps without hooks"

    def test_no_fit_without_clamps_raises(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 30.0)
        with pytest.raises(
            AnchorageLengthError, match="inside the support - even with hooks"
        ):
            ac.run(available_space=27.0, left=True)

    def test_zero_width_support_raises(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(
            layer_16mm_good, 20.0, left_support=Support(0.0, 0.0, 0.0)
        )
        with pytest.raises(AnchorageLengthError, match="No length inside the support"):
            ac.run(available_space=17.0, left=True, allow_clamp=True)

    def test_right_outer_support(self, layer_16mm_good: Layer) -> None:
        """A = 570 + 28 = 598 cm reaches the right support (590-610)"""
        ac = _make_support_ac(layer_16mm_good, 570.0)
        clamps = ac.run(available_space=27.0, left=False, allow_clamp=True)
        assert layer_16mm_good.right_clamps is clamps, "Clamps stored on the right"
        for bar in layer_16mm_good.bars:
            assert_approx(bar.right_length, 20.0 + 15.7, "Face distance + room (cm)")


_END_SUPPORT = Support(0.0, -15.0, 15.0)  # room 30 - 2.5 = 27.5 cm


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestRunIntoEndSupport:
    """Tests for run() anchoring the bars inside the end support with its own l_b,nec when Section 18.3.2.3.1 does not fit.

    Section at 50 cm, 35 cm from the face: A = 50 - 28 = 22 cm stays short of the face
    at 15 cm, and the 62 cm up to the beam's end are less than l_b + a_l = 81.4 cm
    (65.4 cm hooked, against 60.2 cm of hooked space).
    """

    def test_straight_bars_without_clamps(self, layer_16mm_good: Layer) -> None:
        """V_Sd = 40 kN: A_s,vão / 3 = 0.67 cm² of 2.01 cm² needs 17.7 cm, inside the 27.5 cm room"""
        ac = _make_support_ac(
            layer_16mm_good,
            50.0,
            left_support=_END_SUPPORT,
            support_shears=(40.0, 0.0, 0.0),
        )
        clamps = ac.run(available_space=62.0, left=True, allow_clamp=True)
        assert clamps is None, "The bars anchor inside the support without clamps"
        for bar in layer_16mm_good.bars:
            assert not bar.left_hook_enabled, "Straight bars fit inside the support"
            assert_approx(
                bar.left_length,
                35.0 + ac.outer_support_anchorage_length(0),
                "Face distance + length past the face (cm)",
            )
        assert_approx(
            ac.summaries[0].necessary_length,
            ac.outer_support_necessary_length(0),
            "Summary keeps the support's l_b,nec (cm)",
        )

    def test_only_when_clamps_are_allowed(self, layer_16mm_good: Layer) -> None:
        """The first pass still refuses bars that do not fit before the beam's end"""
        ac = _make_support_ac(
            layer_16mm_good,
            50.0,
            left_support=_END_SUPPORT,
            support_shears=(40.0, 0.0, 0.0),
        )
        with pytest.raises(AnchorageLengthError, match="even with hooks"):
            ac.run(available_space=62.0, left=True)

    def test_clamps_complete_the_support_length(self, layer_16mm_good: Layer) -> None:
        """A_s,calc = A_s,ef: the hooked 37.4 cm do not fit in 27.5 + 3 - 4.8 = 25.7 cm"""
        ac = _make_support_ac(layer_16mm_good, 50.0, left_support=_END_SUPPORT)
        with patch.object(
            AnchorageCalculator,
            "_build_clamp_calculator",
            autospec=True,
            side_effect=AnchorageCalculator._build_clamp_calculator,  # pyright: ignore[reportPrivateUsage]
        ) as build:
            clamps = ac.run(available_space=62.0, left=True, allow_clamp=True)
        assert isinstance(clamps, Clamps), "Clamps complete the anchorage"
        _, support_index, available_length, necessary_length = build.call_args.args
        assert support_index == 0, "Clamps sit in the end support"
        assert_approx(available_length, 25.7, "Hooked space inside the support (cm)")
        assert_approx(
            necessary_length,
            ac.outer_support_anchorage_length(0),
            "max(l_b,nec, r + 5.5φ, 6 cm) with hooks (cm)",
        )
        for bar in layer_16mm_good.bars:
            assert bar.left_hook_enabled, "Clamped bars keep their hooks"
            assert_approx(bar.left_length, 35.0 + 25.7, "Face distance + space (cm)")


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestRunInnerSupport:
    """Tests for run() anchoring 10φ past an inner support's face."""

    def test_ten_diameters_past_face(self, layer_16mm_good: Layer) -> None:
        """Face at 290 cm, 20 cm from the section; 10φ = 16 cm"""
        ac = _make_support_ac(layer_16mm_good, 270.0)
        clamps = ac.run(available_space=327.0, left=False, allow_clamp=True)
        assert clamps is None, "Inner supports never take clamps"
        for bar in layer_16mm_good.bars:
            assert not bar.right_hook_enabled, "Straight bars past the face"
            assert_approx(bar.right_length, 36.0, "Face distance + 10φ (cm)")

    def test_left_side(self, layer_16mm_good: Layer) -> None:
        """Face at 310 cm, 20 cm from the section at 330 cm"""
        ac = _make_support_ac(layer_16mm_good, 330.0)
        ac.run(available_space=327.0, left=True)
        for bar in layer_16mm_good.bars:
            assert_approx(bar.left_length, 36.0, "Face distance + 10φ (cm)")

    def test_no_space_raises(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 270.0)
        with pytest.raises(AnchorageLengthError, match="10φ past"):
            ac.run(available_space=30.0, left=False)

    def test_clamps_when_no_space(self, layer_16mm_good: Layer) -> None:
        """Hooked space 30 + 3 - max(3, 4.8) = 28.2 cm; 8.2 cm past the face"""
        ac = _make_support_ac(layer_16mm_good, 270.0)
        clamps = ac.run(available_space=30.0, left=False, allow_clamp=True)
        assert isinstance(clamps, Clamps), "run() should return the clamps"
        assert layer_16mm_good.right_clamps is clamps, "Clamps stored on the right"
        for bar in layer_16mm_good.bars:
            assert bar.right_hook_enabled, "Clamped bars keep their hooks"
            assert_approx(bar.right_length, 28.2, "Hook-adjusted space (cm)")

    @pytest.mark.usefixtures("tall_hooks")
    def test_hooks_that_do_not_fit_block_clamps(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 270.0)
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.run(available_space=30.0, left=False, allow_clamp=True)
        assert layer_16mm_good.right_clamps is None, "No clamps without hooks"

    def test_clamps_get_length_past_face(self, layer_16mm_good: Layer) -> None:
        """Clamps get 28.2 - 20 = 8.2 cm past the face and 10φ = 16 cm needed"""
        ac = _make_support_ac(layer_16mm_good, 270.0)
        with patch.object(
            AnchorageCalculator,
            "_build_clamp_calculator",
            autospec=True,
            side_effect=AnchorageCalculator._build_clamp_calculator,  # pyright: ignore[reportPrivateUsage]
        ) as build:
            ac.run(available_space=30.0, left=False, allow_clamp=True)
        _, support_index, available_length, necessary_length = build.call_args.args
        assert support_index == 1, "Clamps sit in the inner support"
        assert_approx(available_length, 8.2, "Length past the face (cm)")
        assert_approx(necessary_length, 16.0, "10φ needed past the face (cm)")

    def test_no_length_past_face_for_clamps_raises(
        self, layer_16mm_good: Layer
    ) -> None:
        """Hooked space 21 + 3 - 4.8 = 19.2 cm stops short of the face 20 cm away"""
        ac = _make_support_ac(layer_16mm_good, 270.0)
        with pytest.raises(
            AnchorageLengthError, match="No length past the support's face"
        ):
            ac.run(available_space=21.0, left=False, allow_clamp=True)


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestSupportAnchorageLength:
    """Tests for the length past the section that anchors inside a support (cm)."""

    def test_inner_support_ten_diameters(self, layer_16mm_good: Layer) -> None:
        """Face at 290 cm, 100 cm from the section at 190 cm; 10φ = 16 cm"""
        ac = _make_support_ac(layer_16mm_good, 190.0)
        assert_approx(
            ac.support_anchorage_length(1, left=False),
            116.0,
            "Face distance + 10φ (cm)",
        )

    def test_inner_support_from_the_right(self, layer_16mm_good: Layer) -> None:
        """Face at 310 cm, 100 cm from the section at 410 cm"""
        ac = _make_support_ac(layer_16mm_good, 410.0)
        assert_approx(
            ac.support_anchorage_length(1, left=True),
            116.0,
            "Face distance + 10φ (cm)",
        )

    def test_outer_support(self, layer_16mm_good: Layer) -> None:
        """Face at 10 cm, 140 cm from the section at 150 cm"""
        ac = _make_support_ac(layer_16mm_good, 150.0)
        length = ac.support_anchorage_length(0, left=True)
        assert_approx(
            length,
            140.0 + ac.outer_support_anchorage_length(0),
            "Face distance + max(l_b,nec, r + 5.5φ, 6 cm) (cm)",
        )

    def test_does_not_change_the_bars(self, layer_16mm_good: Layer) -> None:
        ac = _make_support_ac(layer_16mm_good, 150.0)
        ac.support_anchorage_length(0, left=True)
        for bar in layer_16mm_good.bars:
            assert bar.left_length == 0.0, "Only measures; the bars keep their length"


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestAnchorIntoSupport:
    """Tests for anchoring a layer inside a support its shifted point does not reach."""

    def test_inner_support(self, layer_16mm_good: Layer) -> None:
        """A = 190 + 28 = 218 cm stays short of the face at 290 cm"""
        ac = _make_support_ac(layer_16mm_good, 190.0)
        clamps = ac.anchor_into_support(1, 407.0, left=False, allow_clamp=False)
        assert clamps is None, "Inner supports anchor straight"
        for bar in layer_16mm_good.bars:
            assert not bar.right_hook_enabled, "Straight bars past the face"
            assert_approx(bar.right_length, 116.0, "Face distance + 10φ (cm)")
        assert len(ac.summaries) == 1, "One summary for the anchored side"

    def test_outer_support(self, layer_16mm_good: Layer) -> None:
        """Support -40..40: straight bars fit; face 110 cm from the section"""
        ac = _make_support_ac(
            layer_16mm_good, 150.0, left_support=Support(0.0, -40.0, 40.0)
        )
        ac.anchor_into_support(0, 147.0, left=True, allow_clamp=False)
        expected = 110.0 + ac.outer_support_anchorage_length(0)  # cm
        for bar in layer_16mm_good.bars:
            assert_approx(bar.left_length, expected, "Face distance + past face (cm)")

    def test_outer_support_clamps(self, layer_16mm_good: Layer) -> None:
        """Support -10..10: room 17.5 cm, 15.7 cm with the hook cover"""
        ac = _make_support_ac(layer_16mm_good, 150.0)
        clamps = ac.anchor_into_support(0, 147.0, left=True, allow_clamp=True)
        assert isinstance(clamps, Clamps), "Clamps complete the anchorage"
        for bar in layer_16mm_good.bars:
            assert_approx(bar.left_length, 140.0 + 15.7, "Face distance + room (cm)")


# ---------------------------------------------------------------------------
# TestRunEndSupport
# ---------------------------------------------------------------------------

_END_SUPPORTS = [Support(0.0, -10.0, 10.0), Support(_BEAM_LENGTH, 485.0, 515.0)]


def _make_end_support_ac(
    layer: Layer,
    center: float,
    *,
    is_tensioned: bool = True,
    supports: list[Support] | None = None,
) -> AnchorageCalculator:
    """Construct an AnchorageCalculator centered on an end support of a 500 cm beam

    Layers below mid-height are bottom bars; above it, top bars.
    """
    reinforcement = types.SimpleNamespace(
        chosen_bars=[layer],
        is_bottom_reinforcement=layer.y_centroid_position < 30.0,
        is_tensioned=is_tensioned,
        beam=types.SimpleNamespace(
            height=60.0,
            length=_BEAM_LENGTH,
            supports=_END_SUPPORTS if supports is None else supports,
        ),
        required_area=2.0,
        area=2.0,
        center_position=center,
        moment_zeros=(),
        span_moment=None,
        layer_moment_band=_unstaggered,
    )
    return AnchorageCalculator(
        moment_shift=28.0,
        steel=Steel.CA50,
        layer_index=0,
        reinforcement=reinforcement,  # pyright: ignore[reportArgumentType]
        id="Test",
    )


@pytest.mark.usefixtures("nominal_covering_3cm")
class TestRunEndSupport:
    """Tests for run_end_support() — bars centered on an end support (x = 0 or x = L)."""

    @pytest.mark.parametrize(
        ("left", "center", "horizontal"),
        [(True, 0.0, 5.2), (False, _BEAM_LENGTH, 10.2)],
        ids=["start", "end"],
    )
    def test_top_tensioned_bars_bend_into_frame_joint(
        self, layer_16mm_poor: Layer, left: bool, center: float, horizontal: float
    ) -> None:
        """Half widths 10 and 15 cm minus 3φ = 4.8 cm; D = 15φ = 24 cm; leg = 0.7 l_b"""
        ac = _make_end_support_ac(layer_16mm_poor, center)
        ac.run_end_support(left=left)
        leg = 0.7 * ac.basic_anchorage_length  # cm, A_s,calc = A_s,ef
        for bar in layer_16mm_poor.bars:
            hook_enabled = bar.left_hook_enabled if left else bar.right_hook_enabled
            geometry = bar.left_hook_geometry if left else bar.right_hook_geometry
            length = bar.left_length if left else bar.right_length
            assert hook_enabled, "The bar should be hooked into the pillar"
            assert geometry is not None, "The hook should be a frame-joint one"
            assert_approx(geometry.pin_diameter, 24.0, "D = 15φ for CA-50 (cm)")
            assert_approx(geometry.tip_length, leg, "Leg = l_b,nec with α = 0.7 (cm)")
            assert_approx(length, horizontal, "Axis to outer face − 3φ (cm)")

    @pytest.mark.usefixtures("tall_hooks")
    def test_frame_joint_skips_section_height_check(
        self, layer_16mm_poor: Layer
    ) -> None:
        ac = _make_end_support_ac(layer_16mm_poor, 0.0)
        ac.run_end_support(left=True)  # the leg goes into the pillar

    def test_zero_width_support_gets_no_horizontal_length(
        self, layer_16mm_poor: Layer
    ) -> None:
        supports = [Support(0.0, 0.0, 0.0), Support(_BEAM_LENGTH, 500.0, 500.0)]
        ac = _make_end_support_ac(layer_16mm_poor, 0.0, supports=supports)
        ac.run_end_support(left=True)
        for bar in layer_16mm_poor.bars:
            assert bar.left_length == 0.0, "No room over a zero-width support"
            assert bar.left_hook_geometry is not None, "Still a frame-joint hook"

    @pytest.mark.parametrize(
        ("good_adherence", "is_tensioned"),
        [(True, True), (False, False)],
        ids=["bottom", "compressed-top"],
    )
    def test_other_bars_keep_standard_hook(
        self, good_adherence: bool, is_tensioned: bool
    ) -> None:
        layer = _make_layer(16.0, good_adherence=good_adherence)
        ac = _make_end_support_ac(layer, 0.0, is_tensioned=is_tensioned)
        ac.run_end_support(left=True)
        for bar in layer.bars:
            assert bar.left_hook_enabled, "The bar keeps its hook"
            assert bar.left_hook_geometry is None, "The hook is the standard one"
            assert_approx(
                bar.left_length,
                10.0 - max(3.0, 3 * 1.6),
                "Axis to the outer face, with the hook cover (cm)",
            )

    @pytest.mark.usefixtures("tall_hooks")
    def test_other_bars_check_hook_fits(self, layer_16mm_good: Layer) -> None:
        ac = _make_end_support_ac(layer_16mm_good, 0.0)
        with pytest.raises(HookDoesNotFitError, match="Hooks do not fit"):
            ac.run_end_support(left=True)


# ---------------------------------------------------------------------------
# Staggering by layer (NBR 6118 - Section 18.3.2.3.1, Figure 18.3)
# ---------------------------------------------------------------------------

_STAGGER_MOMENT = 40.0  # kN.m, at the section (x = 250 cm)
_STAGGER_HALF_WIDTH = 200.0  # cm, from the section to each zero of the diagram
_HALF_MOMENT_OFFSET = _STAGGER_HALF_WIDTH * sqrt(0.5)  # cm, where M = M0 / 2
_LOWER_BAND = (0.0, _STAGGER_MOMENT / 2)  # kN.m, first of two equal layers
_UPPER_BAND = (_STAGGER_MOMENT / 2, _STAGGER_MOMENT)  # kN.m, innermost layer
_STAGGER_ZEROS = (50.0, 450.0)  # cm


def _parabola_positions(level: float) -> list[float]:
    """Return where M(x) = M0 (1 - ((x - 250) / 200)²) equals a level (cm)"""
    ratio = 1 - level / _STAGGER_MOMENT
    if ratio < 0:
        return []
    offset = _STAGGER_HALF_WIDTH * sqrt(ratio)  # cm
    return [_STUB_CENTER - offset, _STUB_CENTER + offset]


def _make_staggered_ac(
    band: tuple[float, float],
    *,
    moment_zeros: tuple[float, ...] = _STAGGER_ZEROS,
    span_moment: float | None = None,
    supports: tuple[Support, ...] = (),
) -> AnchorageCalculator:
    """Construct an AnchorageCalculator for a 16 mm layer staggered over a parabolic diagram

    The diagram peaks at 40 kN.m on the section (250 cm) and drops to zero 200 cm
    away on each side; a_l = 28 cm.
    """
    layer = _make_layer(16.0, good_adherence=True)

    def layer_moment_band(layer_index: int) -> tuple[float, float]:
        return band

    reinforcement = types.SimpleNamespace(
        chosen_bars=[layer],
        is_bottom_reinforcement=True,
        beam=types.SimpleNamespace(
            height=60.0, length=_STUB_BEAM_LENGTH, supports=list(supports)
        ),
        required_area=2.0,
        area=2.0,
        center_position=_STUB_CENTER,
        moment_zeros=moment_zeros,
        span_moment=span_moment,
        section_moment=_STAGGER_MOMENT,
        moment_positions=_parabola_positions,
        layer_moment_band=layer_moment_band,
    )
    return AnchorageCalculator(
        moment_shift=28.0,
        steel=Steel.CA50,
        layer_index=0,
        reinforcement=reinforcement,  # pyright: ignore[reportArgumentType]
        id="Test",
    )


class TestStaggeredAnchorageLength:
    """Tests for max(l_A + l_b,nec, l_B + 10φ) + a_l of staggered layers (cm)."""

    def test_innermost_layer_starts_at_the_section(self) -> None:
        ac = _make_staggered_ac(_UPPER_BAND)
        ac.left = True
        assert ac.stress_start_distance == 0.0, (
            "the top band ends at M: A is the section"
        )

    def test_innermost_layer_is_cut_at_its_band_bottom(self) -> None:
        """B is where M = M0 / 2, 141.42 cm away"""
        ac = _make_staggered_ac(_UPPER_BAND)
        ac.left = True
        assert_approx(
            ac.length_past_cut_point,
            _HALF_MOMENT_OFFSET + 10 * 1.6,
            "l_B + 10φ of the innermost layer (cm)",
        )
        assert_approx(
            ac.total_anchorage_length,
            max(ac.necessary_anchorage_length, _HALF_MOMENT_OFFSET + 16.0) + 28.0,
            "innermost layer: max(l_b,nec, l_B + 10φ) + a_l (cm)",
        )

    @pytest.mark.parametrize("left", [True, False], ids=["left", "right"])
    def test_first_layer_runs_past_the_zero(self, left: bool) -> None:
        """A is where M = M0 / 2 (141.42 cm); B is the zero, 200 cm away"""
        ac = _make_staggered_ac(_LOWER_BAND)
        ac.left = left
        assert_approx(
            ac.stress_start_distance,
            _HALF_MOMENT_OFFSET,
            "l_A of the first layer (cm)",
        )
        assert_approx(
            ac.total_anchorage_length,
            max(_HALF_MOMENT_OFFSET + ac.necessary_anchorage_length, 200.0 + 16.0)
            + 28.0,
            "first layer: max(l_A + l_b,nec, l_B + 10φ) + a_l (cm)",
        )

    def test_first_layer_outlasts_the_innermost(self) -> None:
        first = _make_staggered_ac(_LOWER_BAND)
        innermost = _make_staggered_ac(_UPPER_BAND)
        first.left = innermost.left = True
        assert first.total_anchorage_length > innermost.total_anchorage_length, (
            "the first layer should be the longest"
        )

    def test_single_layer_matches_the_unstaggered_length(
        self, layer_16mm_good: Layer
    ) -> None:
        """A whole-moment band starts at the section and is cut at the zero"""
        staggered = _make_staggered_ac((0.0, _STAGGER_MOMENT))
        unstaggered = _make_ac(layer_16mm_good, 2.0, 2.0, moment_zeros=_STAGGER_ZEROS)
        staggered.left = unstaggered.left = True
        assert_approx(
            staggered.total_anchorage_length,
            unstaggered.total_anchorage_length,
            "one layer keeps the unstaggered length (cm)",
        )

    def test_cut_point_past_the_zero_falls_back_to_the_zero(self) -> None:
        """A zero 50 cm away comes before M = M0 / 2: B falls back to it"""
        ac = _make_staggered_ac(_UPPER_BAND, moment_zeros=(200.0, 450.0))
        ac.left = True
        assert_approx(
            ac.length_past_cut_point,
            50.0 + 16.0,
            "l_B + 10φ up to the zero (cm)",
        )

    def test_band_top_past_the_zero_falls_back_to_the_cut_point(self) -> None:
        """M = M0 / 2 lies past the zero 50 cm away: A falls back to the zero"""
        ac = _make_staggered_ac(_LOWER_BAND, moment_zeros=(200.0, 450.0))
        ac.left = True
        assert_approx(ac.stress_start_distance, 50.0, "l_A at the cut point (cm)")


class TestStaggeredReachedSupport:
    """Tests for the shifted start of each layer's anchorage reaching a support."""

    _SUPPORTS = (Support(70.0, 60.0, 90.0), Support(430.0, 410.0, 440.0))

    def test_first_layer_reaches_the_support(self) -> None:
        """A − a_l = 250 − 141.42 − 28 = 80.58 cm, past the face at 90 cm"""
        ac = _make_staggered_ac(
            _LOWER_BAND, span_moment=_STAGGER_MOMENT, supports=self._SUPPORTS
        )
        ac.left = True
        assert ac._reached_support_index == 0, (  # pyright: ignore[reportPrivateUsage]
            "the first layer's shifted A reaches the support"
        )

    def test_innermost_layer_falls_short(self) -> None:
        """A − a_l = 250 − 28 = 222 cm, short of the face at 90 cm"""
        ac = _make_staggered_ac(
            _UPPER_BAND, span_moment=_STAGGER_MOMENT, supports=self._SUPPORTS
        )
        ac.left = True
        assert ac._reached_support_index is None, (  # pyright: ignore[reportPrivateUsage]
            "the innermost layer's shifted A stays in the span"
        )
