"""Canonical model identity resolution — §2.6 "model identity".

A real ingestion client can't read the vendor's internal alias table; it has
to know, from experience operating against that vendor's API, which raw
strings collapse to which canonical model. This table encodes that
knowledge independently of the generator's `events.py` (which emits the raw
strings) — the two are hand-authored to agree, the same way a real client's
model list would be kept in sync with a real vendor's model catalog.
"""
from __future__ import annotations

# raw vendor string -> canonical model_key
_RAW_TO_CANONICAL: dict[str, str] = {
    "claude-sonnet-4-5": "claude-sonnet-4-5",
    "claude-sonnet-4-5-20250929": "claude-sonnet-4-5",
    "claude-haiku-4-5": "claude-haiku-4-5",
    "claude-haiku-4-5-20251001": "claude-haiku-4-5",
    "gpt-5-codex": "gpt-5-codex",
    "gpt-5-codex-2025-11-01": "gpt-5-codex",
    "gpt-5-mini": "gpt-5-mini",
    "gpt-5-mini-2025-08-07": "gpt-5-mini",
    "gemini-2.5-pro": "gemini-2.5-pro",
    "gemini-2.5-pro-002": "gemini-2.5-pro",
    "yavar-inhouse-7b": "yavar-inhouse-7b",
}


def resolve_model(raw_model: str | None) -> str | None:
    """Returns the canonical model_key, or None if unrecognized (-> quarantine)."""
    if not raw_model:
        return None
    return _RAW_TO_CANONICAL.get(raw_model.strip())
