"""Tests for src/errors/anchorage.py."""

from src.errors.anchorage import (
    AnchorageError,
    AnchorageLengthError,
    ClampsDoNotFitError,
    HookDoesNotFitError,
    SkinAnchorageError,
    SupportBarsShortError,
)
from src.errors.design import BeamDesignError


class TestAnchorageError:
    """Every anchorage failure is a beam design error."""

    def test_is_a_beam_design_error(self) -> None:
        assert issubclass(AnchorageError, BeamDesignError), (
            "an anchorage failure is a beam design error"
        )

    def test_leaves_are_anchorage_errors(self) -> None:
        for leaf in (
            AnchorageLengthError,
            ClampsDoNotFitError,
            HookDoesNotFitError,
            SkinAnchorageError,
            SupportBarsShortError,
        ):
            assert issubclass(leaf, AnchorageError), (
                f"{leaf.__name__} should be an AnchorageError"
            )


class TestLeafMessages:
    """Each anchorage error keeps the engine's original text and its fields."""

    def test_length(self) -> None:
        message = "Not enough space for anchorage - even with hooks."
        error = AnchorageLengthError(
            message, available_length=10.0, required_length=25.0
        )
        assert str(error) == message, "the text should be the engine's message"
        assert error.available_length == 10.0, "the room should be kept (cm)"
        assert error.required_length == 25.0, "the need should be kept (cm)"

    def test_hook(self) -> None:
        error = HookDoesNotFitError(hook_height=25.0, room=22.0)
        assert str(error) == (
            "Hooks do not fit in the section height. "
            "Hook height: 25.00 cm, Room: 22.00 cm."
        ), "the text should match the engine's message"

    def test_clamps(self) -> None:
        error = ClampsDoNotFitError(required_area=3.5)
        assert str(error) == (
            "No clamp arrangement fits in the section for 3.50 cm^2."
        ), "the text should match the engine's message"

    def test_support_bars(self) -> None:
        error = SupportBarsShortError(
            support_index=1, carried_area=0.5, share=0.333, required_area=1.0
        )
        assert str(error) == (
            "Bars carried to support 1 (0.500 cm²) are below 0.333 of the span's "
            "area (1.000 cm²)."
        ), "the text should match the engine's message"

    def test_skin(self) -> None:
        error = SkinAnchorageError(
            pillar_id="P1",
            hooked=True,
            available_length=16.5,
            required_length=17.62,
            min_pillar_width=20.12,
        )
        assert str(error) == (
            "Skin bars cannot be anchored in end pillar P1: the hooked bars need "
            "17.62 cm inside it, but only 16.50 cm are available. "
            "Increase the pillar's dimension along the beam to at least 20.1 cm."
        ), "the text should tell the user to enlarge the pillar"
        assert error.min_pillar_width == 20.12, "the pillar width should be kept (cm)"
