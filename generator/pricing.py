"""Reference table: pricing.

>=5 models across >=4 vendors, one in-house model, one model (claude-sonnet-4-5)
repriced mid-history via a second row with a later `effective_from`.

Canonical `model_key` values here are what the normalizer must resolve every
raw vendor model string down to (including dated/versioned variants emitted
by the event generator, e.g. `claude-sonnet-4-5-20250929`).
"""
from __future__ import annotations

from datetime import date

import sprints as sprints_mod

BASELINE_EFFECTIVE_FROM = date(2026, 1, 1).isoformat()

# In-house model gets its own pseudo-vendor so the "vendor" column still
# reads sensibly (it's not a "no vendor" model, it's built by Yavar).
VENDOR_INHOUSE = "Yavar"


def _reprice_effective_from() -> str:
    sprints = sprints_mod.generate(None)
    sprint_10 = next(s for s in sprints if s["sprint_number"] == 10)
    return sprint_10["start_date"]


def generate(_rng) -> list[dict]:
    reprice_date = _reprice_effective_from()

    rows = [
        # claude-sonnet-4-5: repriced mid-history (two rows, same model_key).
        {
            "model_key": "claude-sonnet-4-5",
            "vendor": "Anthropic",
            "input_usd_per_mtok": 3.00,
            "output_usd_per_mtok": 15.00,
            "cached_input_usd_per_mtok": 0.30,
            "effective_from": BASELINE_EFFECTIVE_FROM,
        },
        {
            "model_key": "claude-sonnet-4-5",
            "vendor": "Anthropic",
            "input_usd_per_mtok": 2.50,
            "output_usd_per_mtok": 12.50,
            "cached_input_usd_per_mtok": 0.25,
            "effective_from": reprice_date,
        },
        {
            "model_key": "claude-haiku-4-5",
            "vendor": "Anthropic",
            "input_usd_per_mtok": 0.80,
            "output_usd_per_mtok": 4.00,
            "cached_input_usd_per_mtok": 0.08,
            "effective_from": BASELINE_EFFECTIVE_FROM,
        },
        {
            "model_key": "gpt-5-codex",
            "vendor": "OpenAI",
            "input_usd_per_mtok": 1.75,
            "output_usd_per_mtok": 7.00,
            "cached_input_usd_per_mtok": 0.44,
            "effective_from": BASELINE_EFFECTIVE_FROM,
        },
        {
            "model_key": "gpt-5-mini",
            "vendor": "OpenAI",
            "input_usd_per_mtok": 0.30,
            "output_usd_per_mtok": 1.20,
            "cached_input_usd_per_mtok": 0.075,
            "effective_from": BASELINE_EFFECTIVE_FROM,
        },
        {
            "model_key": "gemini-2.5-pro",
            "vendor": "Google",
            "input_usd_per_mtok": 1.25,
            "output_usd_per_mtok": 5.00,
            "cached_input_usd_per_mtok": 0.31,
            "effective_from": BASELINE_EFFECTIVE_FROM,
        },
        {
            "model_key": "yavar-inhouse-7b",
            "vendor": VENDOR_INHOUSE,
            "input_usd_per_mtok": 0.15,
            "output_usd_per_mtok": 0.45,
            "cached_input_usd_per_mtok": 0.05,
            "effective_from": BASELINE_EFFECTIVE_FROM,
        },
    ]
    return rows
