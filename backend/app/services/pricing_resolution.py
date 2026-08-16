"""Time-versioned pricing resolution and cost computation — §2.6 "cost"."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class RateLite:
    effective_from: date
    input_usd_per_mtok: float
    output_usd_per_mtok: float
    cached_input_usd_per_mtok: float


def resolve_rate(rates: list[RateLite], event_date: date) -> RateLite | None:
    """Row with the greatest effective_from <= event_date."""
    applicable = [r for r in rates if r.effective_from <= event_date]
    if not applicable:
        return None
    return max(applicable, key=lambda r: r.effective_from)


def compute_cost(billable_input: int, cached_input: int, output_tokens: int, rate: RateLite) -> float:
    return (
        (billable_input / 1_000_000) * float(rate.input_usd_per_mtok)
        + (output_tokens / 1_000_000) * float(rate.output_usd_per_mtok)
        + (cached_input / 1_000_000) * float(rate.cached_input_usd_per_mtok)
    )
