"""Token math (§2.6) is called out as the single highest-value place to be
careful — these tests exercise all three payload shapes plus the
timestamp/dedupe/quarantine rules around them."""
from datetime import timezone

from app.services import normalization as norm


def _anthropic_event(**overrides):
    base = {
        "id": "evt_ant_0000001",
        "type": "usage.completion",
        "created_at": "2026-07-19T18:12:36Z",
        "actor": {"email": "dan.k@qualimetrix.io"},
        "model": "claude-haiku-4-5",
        "usage": {"input_tokens": 26302, "output_tokens": 5977, "cache_read_input_tokens": 17415},
        "metadata": {"activity": "code_generation", "repo": "vertex-analytics", "suggestions_offered": 3, "suggestions_accepted": 2},
        "latency_ms": 1022,
    }
    base.update(overrides)
    return base


def _openai_event(**overrides):
    base = {
        "event_id": "evt-oai-0000001",
        "object": "usage.record",
        "timestamp": 1780503342,
        "user": "oscar.c@qualimetrix.io",
        "model": "gpt-5-codex",
        "prompt_tokens": 46725,
        "completion_tokens": 7417,
        "cached_tokens": 14997,
        "n_requests": 1,
        "tags": {"task": "documentation", "project": "nimbus-billing"},
        "accepted": True,
        "latency_seconds": 2.08,
    }
    base.update(overrides)
    return base


def _inhouse_event(**overrides):
    base = {
        "uid": "ih_0000001",
        "ts": "2026-06-14 19:24:57+0530",
        "user_id": "emp_0124",
        "model_name": "yavar-inhouse-7b",
        "tokens_in": 11840,
        "tokens_out": 1596,
        "cached_tokens": 900,
        "cost_usd": None,
        "purpose": "code_generation",
        "project": "atlas-core",
        "accept": "partial",
        "latency": "1.0s",
    }
    base.update(overrides)
    return base


class TestShapeDetection:
    def test_detects_anthropic(self):
        assert norm.detect_shape(_anthropic_event()) == norm.SHAPE_ANTHROPIC

    def test_detects_openai_google(self):
        assert norm.detect_shape(_openai_event()) == norm.SHAPE_OPENAI_GOOGLE

    def test_detects_inhouse(self):
        assert norm.detect_shape(_inhouse_event()) == norm.SHAPE_INHOUSE

    def test_unrecognized_shape(self):
        assert norm.detect_shape({"record_id": "rec_1", "who": "a@b.com"}) == norm.SHAPE_UNRECOGNIZED


class TestTokenMath:
    def test_anthropic_billable_is_input_tokens_directly(self):
        raw = _anthropic_event()
        processed = norm.parse_and_validate(raw, "evt_ant_0000001")
        assert processed.quarantine_reason is None
        assert processed.parsed.billable_input == 26302
        assert processed.parsed.cached_input == 17415
        assert processed.parsed.output_tokens == 5977

    def test_openai_billable_excludes_cached(self):
        raw = _openai_event()
        processed = norm.parse_and_validate(raw, "evt-oai-0000001")
        assert processed.quarantine_reason is None
        # billable = prompt_tokens - cached_tokens
        assert processed.parsed.billable_input == 46725 - 14997
        assert processed.parsed.cached_input == 14997
        assert processed.parsed.output_tokens == 7417

    def test_openai_invalid_when_prompt_less_than_cached(self):
        raw = _openai_event(prompt_tokens=100, cached_tokens=500)
        processed = norm.parse_and_validate(raw, "evt-oai-x")
        assert processed.quarantine_reason == norm.REASON_INVALID_CACHE_MATH

    def test_inhouse_billable_is_tokens_in_directly(self):
        raw = _inhouse_event()
        processed = norm.parse_and_validate(raw, "ih_0000001")
        assert processed.quarantine_reason is None
        assert processed.parsed.billable_input == 11840
        assert processed.parsed.cached_input == 900
        assert processed.parsed.output_tokens == 1596


class TestNegativeTokens:
    def test_anthropic_negative_input(self):
        raw = _anthropic_event(usage={"input_tokens": -100, "output_tokens": 10, "cache_read_input_tokens": 5})
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_NEGATIVE_TOKENS

    def test_openai_negative_prompt_tokens(self):
        raw = _openai_event(prompt_tokens=-100, cached_tokens=10)
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_NEGATIVE_TOKENS

    def test_inhouse_negative_tokens_in(self):
        raw = _inhouse_event(tokens_in=-100)
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_NEGATIVE_TOKENS


class TestTimestampNormalization:
    def test_anthropic_iso8601_utc(self):
        raw = _anthropic_event(created_at="2026-07-19T18:12:36Z")
        processed = norm.parse_and_validate(raw, "x")
        dt = processed.parsed.occurred_at
        assert dt.astimezone(timezone.utc).isoformat() == "2026-07-19T18:12:36+00:00"

    def test_openai_unix_seconds(self):
        raw = _openai_event(timestamp=1780503342)
        processed = norm.parse_and_validate(raw, "x")
        dt = processed.parsed.occurred_at
        assert dt.tzinfo is not None
        assert int(dt.timestamp()) == 1780503342

    def test_inhouse_plus_0530_converts_to_correct_utc(self):
        # 19:24:57 +05:30 -> 13:54:57 UTC
        raw = _inhouse_event(ts="2026-06-14 19:24:57+0530")
        processed = norm.parse_and_validate(raw, "x")
        dt = processed.parsed.occurred_at.astimezone(timezone.utc)
        assert dt.hour == 13
        assert dt.minute == 54
        assert dt.second == 57
        assert dt.day == 14

    def test_anthropic_unparseable_timestamp_quarantined(self):
        raw = _anthropic_event(created_at="not-a-timestamp")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_UNPARSEABLE_TIMESTAMP

    def test_openai_unparseable_timestamp_quarantined(self):
        raw = _openai_event(timestamp="not-a-unix-timestamp")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_UNPARSEABLE_TIMESTAMP

    def test_inhouse_unparseable_timestamp_quarantined(self):
        raw = _inhouse_event(ts="invalid-date-string")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_UNPARSEABLE_TIMESTAMP


class TestMissingIdentity:
    def test_anthropic_missing_email(self):
        raw = _anthropic_event(actor={"email": None})
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_MISSING_IDENTITY

    def test_openai_missing_user(self):
        raw = _openai_event(user=None)
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_MISSING_IDENTITY

    def test_inhouse_missing_user_id(self):
        raw = _inhouse_event(user_id=None)
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_MISSING_IDENTITY


class TestUnknownModel:
    def test_unrecognized_model_string_quarantined(self):
        raw = _anthropic_event(model="totally-unknown-model-xyz")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason == norm.REASON_UNKNOWN_MODEL

    def test_versioned_model_string_resolves_to_canonical(self):
        raw = _anthropic_event(model="claude-sonnet-4-5-20250929")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.quarantine_reason is None
        assert processed.canonical_model == "claude-sonnet-4-5"


class TestDedupeBeforeValidate:
    def test_source_event_id_extractable_even_for_otherwise_invalid_rows(self):
        # A row with a broken timestamp still yields a stable id — the
        # idempotency key must not depend on successful parsing.
        raw = _anthropic_event(created_at="garbage")
        source_event_id = norm.extract_source_event_id(raw)
        assert source_event_id == "evt_ant_0000001"

    def test_unrecognized_shape_gets_a_stable_synthetic_id(self):
        raw = {"record_id": "rec_1", "who": "a@b.com", "tokens": 100}
        id1 = norm.extract_source_event_id(raw)
        id2 = norm.extract_source_event_id(raw)
        assert id1 == id2
        assert id1.startswith("unshaped_")

    def test_unrecognized_shape_quarantined(self):
        raw = {"record_id": "rec_1", "who": "a@b.com", "tokens": 100}
        processed = norm.parse_and_validate(raw, norm.extract_source_event_id(raw))
        assert processed.quarantine_reason == norm.REASON_UNRECOGNIZED_SHAPE


class TestAcceptance:
    def test_anthropic_offered_accepted_can_exceed_one(self):
        raw = _anthropic_event(metadata={"activity": "code_generation", "repo": "x", "suggestions_offered": 5, "suggestions_accepted": 3})
        processed = norm.parse_and_validate(raw, "x")
        assert processed.parsed.offered == 5
        assert processed.parsed.accepted == 3

    def test_openai_boolean_maps_to_offered_1(self):
        raw = _openai_event(accepted=False)
        processed = norm.parse_and_validate(raw, "x")
        assert processed.parsed.offered == 1
        assert processed.parsed.accepted == 0

    def test_inhouse_partial_counts_as_accepted(self):
        raw = _inhouse_event(accept="partial")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.parsed.offered == 1
        assert processed.parsed.accepted == 1

    def test_inhouse_no_does_not_count_as_accepted(self):
        raw = _inhouse_event(accept="no")
        processed = norm.parse_and_validate(raw, "x")
        assert processed.parsed.accepted == 0
