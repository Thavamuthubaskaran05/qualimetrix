"""Three payload shapes -> one UsageEvent shape, plus validation.

Order matters and mirrors §2.6 "dedupe & quarantine ordering": the caller
must extract `source_event_id` and dedupe on it *before* calling
`parse_and_validate` — nothing in here should be required to succeed for the
idempotency key to exist.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone

from app.services import model_resolution, taxonomy

REASON_NEGATIVE_TOKENS = "negative_token_counts"
REASON_UNPARSEABLE_TIMESTAMP = "unparseable_timestamp"
REASON_MISSING_IDENTITY = "missing_identity"
REASON_UNKNOWN_MODEL = "unknown_model"
REASON_UNRECOGNIZED_SHAPE = "unrecognized_shape"
REASON_INVALID_CACHE_MATH = "invalid_cache_math"
REASON_OUT_OF_RANGE_TIMESTAMP = "unparseable_timestamp"  # see note in resolve_sprint()

SHAPE_ANTHROPIC = "anthropic"
SHAPE_OPENAI_GOOGLE = "openai_google"
SHAPE_INHOUSE = "inhouse"
SHAPE_UNRECOGNIZED = "unrecognized"


@dataclass
class ParsedEvent:
    shape: str
    occurred_at: datetime | None
    identity_kind: str | None  # "email" | "employee_id" | None
    raw_identity: str | None
    raw_model: str | None
    billable_input: int | None
    cached_input: int | None
    output_tokens: int | None
    offered: int
    accepted: int
    raw_activity: str | None
    raw_project: str | None
    latency_ms: int | None


@dataclass
class ProcessedEvent:
    source_event_id: str
    quarantine_reason: str | None
    parsed: ParsedEvent | None
    canonical_model: str | None = None


def extract_source_event_id(raw: dict) -> str:
    for key in ("id", "event_id", "uid"):
        val = raw.get(key)
        if val:
            return str(val)
    # Unrecognized shape: no stable vendor id. Use a content hash so the
    # same malformed row is still deduped consistently across re-syncs.
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return f"unshaped_{digest[:32]}"


def detect_shape(raw: dict) -> str:
    if "id" in raw and "usage" in raw:
        return SHAPE_ANTHROPIC
    if "event_id" in raw and ("prompt_tokens" in raw or "completion_tokens" in raw):
        return SHAPE_OPENAI_GOOGLE
    if "uid" in raw and "tokens_in" in raw:
        return SHAPE_INHOUSE
    return SHAPE_UNRECOGNIZED


def _parse_anthropic_ts(raw_val) -> datetime | None:
    if not isinstance(raw_val, str):
        return None
    try:
        return datetime.fromisoformat(raw_val.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_unix_seconds(raw_val) -> datetime | None:
    if not isinstance(raw_val, (int, float)) or isinstance(raw_val, bool):
        return None
    try:
        return datetime.fromtimestamp(raw_val, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _parse_inhouse_ts(raw_val) -> datetime | None:
    if not isinstance(raw_val, str):
        return None
    try:
        return datetime.strptime(raw_val, "%Y-%m-%d %H:%M:%S%z")
    except ValueError:
        return None


def _parse_anthropic(raw: dict) -> ParsedEvent:
    actor = raw.get("actor") or {}
    usage = raw.get("usage") or {}
    metadata = raw.get("metadata") or {}
    return ParsedEvent(
        shape=SHAPE_ANTHROPIC,
        occurred_at=_parse_anthropic_ts(raw.get("created_at")),
        identity_kind="email",
        raw_identity=actor.get("email"),
        raw_model=raw.get("model"),
        billable_input=usage.get("input_tokens"),
        cached_input=usage.get("cache_read_input_tokens"),
        output_tokens=usage.get("output_tokens"),
        offered=int(metadata.get("suggestions_offered") or 0),
        accepted=int(metadata.get("suggestions_accepted") or 0),
        raw_activity=metadata.get("activity"),
        raw_project=metadata.get("repo"),
        latency_ms=raw.get("latency_ms"),
    )


def _parse_openai_google(raw: dict) -> ParsedEvent:
    tags = raw.get("tags") or {}
    prompt_tokens = raw.get("prompt_tokens")
    cached_tokens = raw.get("cached_tokens")
    billable_input = None
    if isinstance(prompt_tokens, (int, float)) and isinstance(cached_tokens, (int, float)):
        billable_input = prompt_tokens - cached_tokens
    latency_seconds = raw.get("latency_seconds")
    latency_ms = int(latency_seconds * 1000) if isinstance(latency_seconds, (int, float)) else None
    return ParsedEvent(
        shape=SHAPE_OPENAI_GOOGLE,
        occurred_at=_parse_unix_seconds(raw.get("timestamp")),
        identity_kind="email",
        raw_identity=raw.get("user"),
        raw_model=raw.get("model"),
        billable_input=billable_input,
        cached_input=cached_tokens,
        output_tokens=raw.get("completion_tokens"),
        offered=1,
        accepted=1 if raw.get("accepted") is True else 0,
        raw_activity=tags.get("task"),
        raw_project=tags.get("project"),
        latency_ms=latency_ms,
    )


def _parse_inhouse(raw: dict) -> ParsedEvent:
    latency_raw = raw.get("latency")
    latency_ms = None
    if isinstance(latency_raw, str) and latency_raw.endswith("s"):
        try:
            latency_ms = int(float(latency_raw[:-1]) * 1000)
        except ValueError:
            latency_ms = None
    accept_raw = raw.get("accept")
    return ParsedEvent(
        shape=SHAPE_INHOUSE,
        occurred_at=_parse_inhouse_ts(raw.get("ts")),
        identity_kind="employee_id",
        raw_identity=raw.get("user_id"),
        raw_model=raw.get("model_name"),
        billable_input=raw.get("tokens_in"),
        cached_input=raw.get("cached_tokens"),
        output_tokens=raw.get("tokens_out"),
        offered=1,
        accepted=1 if accept_raw in ("yes", "partial") else 0,
        raw_activity=raw.get("purpose"),
        raw_project=raw.get("project"),
        latency_ms=latency_ms,
    )


def resolve_sprint(occurred_at: datetime, sprints: list) -> int | None:
    """sprints: iterable of objects/rows with sprint_number, start_date, end_date (date)."""
    d = occurred_at.astimezone(timezone.utc).date()
    for s in sprints:
        if s.start_date <= d <= s.end_date:
            return s.sprint_number
    return None


def parse_and_validate(raw: dict, source_event_id: str) -> ProcessedEvent:
    shape = detect_shape(raw)
    if shape == SHAPE_UNRECOGNIZED:
        return ProcessedEvent(source_event_id, REASON_UNRECOGNIZED_SHAPE, None)

    if shape == SHAPE_ANTHROPIC:
        parsed = _parse_anthropic(raw)
    elif shape == SHAPE_OPENAI_GOOGLE:
        parsed = _parse_openai_google(raw)
    else:
        parsed = _parse_inhouse(raw)

    if parsed.occurred_at is None:
        return ProcessedEvent(source_event_id, REASON_UNPARSEABLE_TIMESTAMP, parsed)

    if not parsed.raw_identity:
        return ProcessedEvent(source_event_id, REASON_MISSING_IDENTITY, parsed)

    # Checked before the generic negative-token guard: prompt_tokens < cached_tokens
    # always makes the derived billable_input negative, which would otherwise
    # always shadow this more specific rule and make it unreachable.
    if shape == SHAPE_OPENAI_GOOGLE:
        prompt_tokens = raw.get("prompt_tokens")
        cached_tokens = raw.get("cached_tokens")
        if isinstance(prompt_tokens, (int, float)) and isinstance(cached_tokens, (int, float)):
            if prompt_tokens >= 0 and cached_tokens >= 0 and prompt_tokens < cached_tokens:
                return ProcessedEvent(source_event_id, REASON_INVALID_CACHE_MATH, parsed)

    for tok in (parsed.billable_input, parsed.cached_input, parsed.output_tokens):
        if tok is None or tok < 0:
            return ProcessedEvent(source_event_id, REASON_NEGATIVE_TOKENS, parsed)

    canonical_model = model_resolution.resolve_model(parsed.raw_model)
    if canonical_model is None:
        return ProcessedEvent(source_event_id, REASON_UNKNOWN_MODEL, parsed)

    return ProcessedEvent(source_event_id, None, parsed, canonical_model)


def canonicalize_activity(raw_activity: str | None) -> str:
    return taxonomy.canonicalize_activity(raw_activity)


def canonicalize_product(raw_project: str | None) -> str:
    return taxonomy.canonicalize_product(raw_project)
