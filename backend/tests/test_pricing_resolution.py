from datetime import date

from app.services.pricing_resolution import RateLite, compute_cost, resolve_rate


def test_resolves_greatest_effective_from_leq_event_date():
    rates = [
        RateLite(date(2026, 1, 1), 3.00, 15.00, 0.30),
        RateLite(date(2026, 7, 13), 2.50, 12.50, 0.25),
    ]
    # Before the reprice date -> old rate.
    rate_before = resolve_rate(rates, date(2026, 6, 1))
    assert rate_before.input_usd_per_mtok == 3.00

    # On/after the reprice date -> new rate.
    rate_on = resolve_rate(rates, date(2026, 7, 13))
    assert rate_on.input_usd_per_mtok == 2.50

    rate_after = resolve_rate(rates, date(2026, 8, 1))
    assert rate_after.input_usd_per_mtok == 2.50


def test_repriced_model_gives_different_cost_across_the_boundary():
    rates = [
        RateLite(date(2026, 1, 1), 3.00, 15.00, 0.30),
        RateLite(date(2026, 7, 13), 2.50, 12.50, 0.25),
    ]
    before = resolve_rate(rates, date(2026, 6, 1))
    after = resolve_rate(rates, date(2026, 7, 13))

    cost_before = compute_cost(1_000_000, 0, 1_000_000, before)
    cost_after = compute_cost(1_000_000, 0, 1_000_000, after)

    assert cost_before != cost_after
    assert cost_before == 3.00 + 15.00
    assert cost_after == 2.50 + 12.50


def test_no_applicable_rate_before_baseline_returns_none():
    rates = [RateLite(date(2026, 1, 1), 3.00, 15.00, 0.30)]
    assert resolve_rate(rates, date(2025, 12, 31)) is None


def test_compute_cost_formula():
    rate = RateLite(date(2026, 1, 1), input_usd_per_mtok=2.0, output_usd_per_mtok=10.0, cached_input_usd_per_mtok=0.5)
    cost = compute_cost(billable_input=500_000, cached_input=200_000, output_tokens=100_000, rate=rate)
    expected = (500_000 / 1e6) * 2.0 + (100_000 / 1e6) * 10.0 + (200_000 / 1e6) * 0.5
    assert abs(cost - expected) < 1e-9
