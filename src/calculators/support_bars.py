"""Carry part of each span's positive reinforcement to its supports."""

from collections.abc import Sequence
from dataclasses import dataclass

from src.calculators.support_tension import (
    ZERO_MOMENT_TOLERANCE,
    support_area_share,
)
from src.errors import EnginePreconditionError, SupportBarsShortError
from src.logger import log_operation, log_property
from src.reinforcement.reinforcement import END_SUPPORT_TOLERANCE, Reinforcement


@dataclass(frozen=True, slots=True)
class SpanRange:
    """A span's extent along the beam and its supports

    Attributes:
        start: Theoretical start support position (cm).
        end: Theoretical end support position (cm).
        start_support_index: Index of the start support in ``beam.supports``.
        end_support_index: Index of the end support in ``beam.supports``.
    """

    start: float
    end: float
    start_support_index: int
    end_support_index: int


def carry_span_bars_to_supports(
    reinforcements: Sequence[Reinforcement], spans: Sequence[SpanRange]
) -> None:
    """Extend each span's bottom layers into its supports until they carry the required share

    For each span, the bottom reinforcement of its greatest positive moment is checked at both supports. A support with a positive moment is skipped: its bars come from that section's own design. Otherwise, the layers already anchored inside a support count towards the share; while the share is not met, the next layer that does not reach the support (layer 0 first) is extended into it.

    Args:
        reinforcements: The beam's chosen reinforcements, of every interest point.
        spans: The beam's spans, left to right.

    Raises:
        SupportBarsShortError: If a span's layers cannot reach the share even when all are extended.
        AnchorageError: Propagated from the anchorage inside a support.

    References:
        ABNT NBR 6118:2026 — Sections 18.3.2.4-c and 18.3.2.4.1
    """
    for span in spans:
        reinforcement = span_reinforcement(reinforcements, span)
        if reinforcement is None:
            continue
        _carry_to_support(reinforcement, span.start_support_index, left=True)
        _carry_to_support(reinforcement, span.end_support_index, left=False)


def span_reinforcement(
    reinforcements: Sequence[Reinforcement], span: SpanRange
) -> Reinforcement | None:
    """Return the span's positive bottom reinforcement with the greatest span moment, or None"""
    candidates = [
        reinforcement
        for reinforcement in reinforcements
        if reinforcement.is_tensioned
        and reinforcement.is_bottom_reinforcement
        and reinforcement.span_moment is not None
        and span.start - END_SUPPORT_TOLERANCE
        <= reinforcement.center_position
        <= span.end + END_SUPPORT_TOLERANCE
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda r: r.span_moment or 0.0)


def _carry_to_support(
    reinforcement: Reinforcement, support_index: int, left: bool
) -> None:
    """Extend the reinforcement's layers into one support, in order, until the share is met

    Raises:
        EnginePreconditionError: If the required area is not set.
        SupportBarsShortError: If the share is not met even with every layer extended.
    """
    if reinforcement.required_area is None or reinforcement.span_moment is None:
        raise EnginePreconditionError(
            f"Reinforcement at {reinforcement.center_position:.2f} cm has no required area or span moment."
        )
    support_moment = reinforcement.support_moment(support_index)  # kN.m
    if support_moment > ZERO_MOMENT_TOLERANCE:
        log_operation(
            f"Support {support_index} has a positive moment ({support_moment:.2f} kN.m); its bars come from the section's own design, none are extended."
        )
        return
    share = support_area_share(support_moment, reinforcement.span_moment)
    required = share * reinforcement.required_area  # cm²

    layer_indices = [
        layer.layer_index for layer in reinforcement.chosen_bars if layer.bars
    ]
    reaching = {
        index: reinforcement.layer_reaches_support(index, support_index, left)
        for index in layer_indices
    }
    carried = sum(
        reinforcement.chosen_bars[index].area
        for index in layer_indices
        if reaching[index]
    )  # cm²
    log_property(
        f"Support {support_index} (M_apoio = {support_moment:.2f} kN.m, M_vão = {reinforcement.span_moment:.2f} kN.m): carried A_s = {carried:.3f} cm², required {share:.3f} A_s,vão = {required:.3f} cm²"
    )

    for index in layer_indices:
        if carried >= required:
            break
        if reaching[index]:
            continue
        log_operation(
            f"Extending layer {index} of the reinforcement at {reinforcement.center_position:.2f} cm into support {support_index} (NBR 6118 - 18.3.2.4-c)."
        )
        reinforcement.extend_layer_to_support(index, support_index, left)
        carried += reinforcement.chosen_bars[index].area

    if carried < required:
        error = SupportBarsShortError(
            support_index=support_index,
            carried_area=carried,
            share=share,
            required_area=required,
        )
        log_operation(error.message)
        raise error
