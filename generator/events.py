"""Raw usage events — the hard part.

Builds >=50,000 raw vendor-shaped event payloads (Anthropic id-keyed,
OpenAI/Google event_id-keyed, in-house uid-keyed), shuffled out of time
order, carrying the distribution shaping and messiness §2.1 requires.

Everything here is deterministic given the shared `random.Random` instance
passed in by `generate.py` — no other source of randomness is used.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, time, timedelta, timezone

import sprints as sprints_mod

BASE_EVENT_COUNT = 49_000
DUPLICATE_RATE = 0.02
DEFECT_COUNTS = {
    "negative_token_counts": 10,
    "unparseable_timestamp": 10,
    "missing_identity": 10,
    "unknown_model": 10,
    "unrecognized_shape": 6,
    "invalid_cache_math": 6,
}
NULL_PROJECT_RATE = 0.08
UNMAPPED_IDENTITY_RATE = 0.02

# Canonical model_key -> raw strings a vendor might actually emit for it,
# including dated/versioned variants that must collapse back to the same
# canonical key downstream (§2.6 "model identity").
MODEL_VARIANTS = {
    "claude-sonnet-4-5": ["claude-sonnet-4-5", "claude-sonnet-4-5-20250929"],
    "claude-haiku-4-5": ["claude-haiku-4-5", "claude-haiku-4-5-20251001"],
    "gpt-5-codex": ["gpt-5-codex", "gpt-5-codex-2025-11-01"],
    "gpt-5-mini": ["gpt-5-mini", "gpt-5-mini-2025-08-07"],
    "gemini-2.5-pro": ["gemini-2.5-pro", "gemini-2.5-pro-002"],
    "yavar-inhouse-7b": ["yavar-inhouse-7b"],
}
VERSIONED_VARIANT_RATE = 0.35

ACTIVITY_VARIANTS = {
    "Code generation": ["code_generation", "code-generation"],
    "Test authoring": ["test_authoring", "test-authoring"],
    "Documentation": ["documentation", "docs"],
    "Review & RCA": ["review_rca", "review-rca", "code_review"],
}
ACTIVITY_WEIGHTS = [
    ("Code generation", 0.52),
    ("Test authoring", 0.20),
    ("Documentation", 0.14),
    ("Review & RCA", 0.14),
]

PROJECTS = [
    "atlas-core", "atlas-gateway",
    "nimbus-billing", "nimbus-invoicing",
    "vertex-analytics", "vertex-reports",
    "comet-mobile", "comet-sync",
    "orion-docs",
]

UNMAPPED_IDENTITIES = [
    {"email": "j.martinez@contractor-agency.com", "employee_id": "emp_9001"},
    {"email": "s.oduya@vendor-staffing.co", "employee_id": "emp_9002"},
    {"email": "l.fischer@contract-devs.io", "employee_id": "emp_9003"},
    {"email": "a.kowalski@extern-tech.com", "employee_id": "emp_9004"},
]

UNKNOWN_MODEL_STRINGS = [
    "text-davinci-003-legacy",
    "unknown-model-xyz",
    "internal-preview-alpha",
    "gpt-3.5-turbo-0301-deprecated",
]

# One deterministically-chosen person: high spend, markedly low acceptance.
PLANTED_PERSON_INDEX = 10


def _weighted_pick(rng, weighted_options):
    total = sum(w for _, w in weighted_options)
    r = rng.uniform(0, total)
    upto = 0.0
    for option, w in weighted_options:
        upto += w
        if r <= upto:
            return option
    return weighted_options[-1][0]


def _sprint_volume_weights(sprint_numbers: list[int]) -> list[tuple[int, float]]:
    lo, hi = min(sprint_numbers), max(sprint_numbers)
    span = hi - lo
    weights = []
    for n in sprint_numbers:
        t = (n - lo) / span if span else 0.0
        weights.append((n, 0.09 + t * (0.19 - 0.09)))
    return weights


def _vendor_mix_for_sprint(sprint_number: int) -> tuple[float, float, float]:
    t = (sprint_number - 6) / (12 - 6)
    inhouse = 0.07 + t * (0.31 - 0.07)
    anthropic = 0.45 - t * (0.45 - 0.33)
    openai_google = max(0.0, 1.0 - inhouse - anthropic)
    return anthropic, openai_google, inhouse


def _cache_ratio_for_sprint(sprint_number: int) -> float:
    t = (sprint_number - 6) / (12 - 6)
    return 0.05 + t * (0.38 - 0.05)


def _assign_person_weights(rng, people: list[dict]) -> dict[str, float]:
    weights: dict[str, float] = {}
    for p in people:
        weights[p["employee_id"]] = rng.paretovariate(2.2)

    ordered = sorted(weights.items(), key=lambda kv: kv[1])
    n = len(ordered)
    near_zero_n = max(3, n // 12)
    power_n = max(2, n // 14)
    for eid, _ in ordered[:near_zero_n]:
        weights[eid] *= 0.03
    for eid, _ in ordered[-power_n:]:
        weights[eid] *= 6.0

    planted = people[PLANTED_PERSON_INDEX]
    weights[planted["employee_id"]] = max(weights.values()) * 1.3
    return weights


def _build_identity_pool(people: list[dict], weights: dict[str, float]):
    pool = []
    for p in people:
        pool.append(
            {
                "kind": "mapped",
                "email": p["email"],
                "employee_id": p["employee_id"],
                "weight": weights[p["employee_id"]],
            }
        )
    real_total = sum(weights.values())
    unmapped_total = real_total * (UNMAPPED_IDENTITY_RATE / (1 - UNMAPPED_IDENTITY_RATE))
    per_unmapped = unmapped_total / len(UNMAPPED_IDENTITIES)
    for u in UNMAPPED_IDENTITIES:
        pool.append({"kind": "unmapped", "email": u["email"], "employee_id": u["employee_id"], "weight": per_unmapped})
    return pool


def _pick_model(rng, canonical_key: str) -> str:
    variants = MODEL_VARIANTS[canonical_key]
    if len(variants) > 1 and rng.random() < VERSIONED_VARIANT_RATE:
        return variants[1]
    return variants[0]


def _pick_activity(rng) -> str:
    canonical = _weighted_pick(rng, ACTIVITY_WEIGHTS)
    return rng.choice(ACTIVITY_VARIANTS[canonical])


def _pick_project(rng) -> str | None:
    if rng.random() < NULL_PROJECT_RATE:
        return None
    return rng.choice(PROJECTS)


def _pick_billable_input(rng) -> int:
    val = rng.lognormvariate(8.2, 0.9)
    return max(150, min(int(val), 120_000))


def _pick_output(rng, billable_input: int) -> int:
    frac = rng.uniform(0.08, 0.45)
    return max(20, int(billable_input * frac))


def _pick_cached(rng, billable_input: int, cache_ratio: float) -> int:
    ratio = max(0.0, min(0.9, rng.gauss(cache_ratio, cache_ratio * 0.3 + 0.01)))
    return int(billable_input * ratio)


def _random_dt_in_sprint(rng, sprint_row: dict) -> datetime:
    start, end = sprints_mod.sprint_date_range(sprint_row)
    span_days = (end - start).days
    day_offset = rng.uniform(0, span_days + 1)
    base = datetime.combine(start, time.min, tzinfo=timezone.utc)
    return base + timedelta(days=day_offset)


def _fmt_anthropic_ts(dt_utc: datetime) -> str:
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_unix_seconds(dt_utc: datetime) -> int:
    return int(dt_utc.timestamp())


def _fmt_inhouse_ts(dt_utc: datetime) -> str:
    local = dt_utc + timedelta(hours=5, minutes=30)
    return local.strftime("%Y-%m-%d %H:%M:%S") + "+0530"


class _Counters:
    def __init__(self):
        self.anthropic = 0
        self.openai = 0
        self.google = 0
        self.inhouse = 0

    def next_id(self, shape: str) -> str:
        if shape == "anthropic":
            self.anthropic += 1
            return f"evt_ant_{self.anthropic:07d}"
        if shape == "openai":
            self.openai += 1
            return f"evt-oai-{self.openai:07d}"
        if shape == "google":
            self.google += 1
            return f"evt-ggl-{self.google:07d}"
        self.inhouse += 1
        return f"ih_{self.inhouse:07d}"


def _build_event(rng, counters: _Counters, identity: dict, sprint_row: dict, model_keys: list[str]):
    sprint_number = sprint_row["sprint_number"]
    anthropic_p, openai_google_p, inhouse_p = _vendor_mix_for_sprint(sprint_number)
    vendor_bucket = _weighted_pick(
        rng, [("anthropic", anthropic_p), ("openai_google", openai_google_p), ("inhouse", inhouse_p)]
    )

    dt_utc = _random_dt_in_sprint(rng, sprint_row)
    cache_ratio = _cache_ratio_for_sprint(sprint_number)
    activity_raw = _pick_activity(rng)
    project_raw = _pick_project(rng)
    force_low_accept = identity["kind"] == "mapped_planted"

    if vendor_bucket == "anthropic":
        model_key = _weighted_pick(rng, [("claude-sonnet-4-5", 0.65), ("claude-haiku-4-5", 0.35)])
        model_raw = _pick_model(rng, model_key)
        billable = _pick_billable_input(rng)
        output = _pick_output(rng, billable)
        cached = _pick_cached(rng, billable, cache_ratio)
        offered = rng.randint(1, 5)
        accepted = rng.randint(0, max(0, offered // 4)) if force_low_accept else rng.randint(int(offered * 0.5), offered)
        shape = "anthropic"
        payload = {
            "id": counters.next_id(shape),
            "type": "usage.completion",
            "created_at": _fmt_anthropic_ts(dt_utc),
            "actor": {"email": identity["email"]},
            "model": model_raw,
            "usage": {
                "input_tokens": billable,
                "output_tokens": output,
                "cache_read_input_tokens": cached,
            },
            "metadata": {
                "activity": activity_raw,
                "repo": project_raw,
                "suggestions_offered": offered,
                "suggestions_accepted": accepted,
            },
            "latency_ms": rng.randint(250, 4500),
        }
        return shape, sprint_number, payload

    if vendor_bucket == "openai_google":
        is_openai = rng.random() < 0.6
        if is_openai:
            model_key = _weighted_pick(rng, [("gpt-5-codex", 0.7), ("gpt-5-mini", 0.3)])
            shape = "openai"
        else:
            model_key = "gemini-2.5-pro"
            shape = "google"
        model_raw = _pick_model(rng, model_key)
        billable = _pick_billable_input(rng)
        output = _pick_output(rng, billable)
        cached = _pick_cached(rng, billable, cache_ratio)
        prompt_tokens = billable + cached
        accepted = rng.random() < 0.15 if force_low_accept else rng.random() < 0.82
        payload = {
            "event_id": counters.next_id(shape),
            "object": "usage.record",
            "timestamp": _fmt_unix_seconds(dt_utc),
            "user": identity["email"],
            "model": model_raw,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": output,
            "cached_tokens": cached,
            "n_requests": 1,
            "tags": {"task": activity_raw, "project": project_raw},
            "accepted": accepted,
            "latency_seconds": round(rng.uniform(0.3, 4.5), 2),
        }
        return shape, sprint_number, payload

    # in-house
    model_key = "yavar-inhouse-7b"
    model_raw = _pick_model(rng, model_key)
    billable = _pick_billable_input(rng)
    output = _pick_output(rng, billable)
    cached = _pick_cached(rng, billable, cache_ratio)
    if force_low_accept:
        accept_raw = _weighted_pick(rng, [("no", 0.75), ("partial", 0.20), ("yes", 0.05)])
    else:
        accept_raw = _weighted_pick(rng, [("yes", 0.68), ("partial", 0.20), ("no", 0.12)])
    payload = {
        "uid": counters.next_id("inhouse"),
        "ts": _fmt_inhouse_ts(dt_utc),
        "user_id": identity["employee_id"],
        "model_name": model_raw,
        "tokens_in": billable,
        "tokens_out": output,
        "cached_tokens": cached,
        "cost_usd": None,
        "purpose": activity_raw,
        "project": project_raw,
        "accept": accept_raw,
        "latency": f"{rng.uniform(0.2, 3.5):.1f}s",
    }
    return "inhouse", sprint_number, payload


def _build_defect_row(rng, counters: _Counters, kind: str, identity_pool: list[dict], sprint_rows: list[dict]):
    identity = rng.choice(identity_pool)
    sprint_row = rng.choice(sprint_rows)
    dt_utc = _random_dt_in_sprint(rng, sprint_row)
    shape = rng.choice(["anthropic", "openai", "inhouse"])

    if kind == "unrecognized_shape":
        return {
            "record_id": f"rec_{rng.randint(1, 999999):06d}",
            "payload_type": "legacy_v0",
            "when": dt_utc.strftime("%Y-%m-%d"),
            "who": identity["email"],
            "tokens": rng.randint(100, 5000),
        }

    if kind == "invalid_cache_math":
        model_raw = _pick_model(rng, rng.choice(["gpt-5-codex", "gpt-5-mini", "gemini-2.5-pro"]))
        prompt_tokens = rng.randint(500, 5000)
        cached_tokens = prompt_tokens + rng.randint(50, 2000)  # cached > prompt: invalid
        actual_shape = "openai" if "gpt" in model_raw else "google"
        return {
            "event_id": counters.next_id(actual_shape),
            "object": "usage.record",
            "timestamp": _fmt_unix_seconds(dt_utc),
            "user": identity["email"],
            "model": model_raw,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": rng.randint(100, 2000),
            "cached_tokens": cached_tokens,
            "n_requests": 1,
            "tags": {"task": _pick_activity(rng), "project": _pick_project(rng)},
            "accepted": rng.random() < 0.5,
            "latency_seconds": round(rng.uniform(0.3, 4.5), 2),
        }

    if shape == "anthropic":
        payload = {
            "id": counters.next_id("anthropic"),
            "type": "usage.completion",
            "created_at": _fmt_anthropic_ts(dt_utc),
            "actor": {"email": identity["email"]},
            "model": "claude-sonnet-4-5",
            "usage": {"input_tokens": 8000, "output_tokens": 1200, "cache_read_input_tokens": 400},
            "metadata": {
                "activity": _pick_activity(rng),
                "repo": _pick_project(rng),
                "suggestions_offered": 2,
                "suggestions_accepted": 1,
            },
            "latency_ms": rng.randint(250, 4500),
        }
        if kind == "negative_token_counts":
            payload["usage"]["input_tokens"] = -abs(payload["usage"]["input_tokens"])
        elif kind == "unparseable_timestamp":
            payload["created_at"] = "not-a-timestamp"
        elif kind == "missing_identity":
            payload["actor"] = {"email": None}
        elif kind == "unknown_model":
            payload["model"] = rng.choice(UNKNOWN_MODEL_STRINGS)
        return payload

    if shape == "openai":
        payload = {
            "event_id": counters.next_id("openai"),
            "object": "usage.record",
            "timestamp": _fmt_unix_seconds(dt_utc),
            "user": identity["email"],
            "model": "gpt-5-codex",
            "prompt_tokens": 6000,
            "completion_tokens": 900,
            "cached_tokens": 300,
            "n_requests": 1,
            "tags": {"task": _pick_activity(rng), "project": _pick_project(rng)},
            "accepted": True,
            "latency_seconds": round(rng.uniform(0.3, 4.5), 2),
        }
        if kind == "negative_token_counts":
            payload["prompt_tokens"] = -payload["prompt_tokens"]
        elif kind == "unparseable_timestamp":
            payload["timestamp"] = "not-a-unix-timestamp"
        elif kind == "missing_identity":
            payload["user"] = None
        elif kind == "unknown_model":
            payload["model"] = rng.choice(UNKNOWN_MODEL_STRINGS)
        return payload

    # inhouse
    payload = {
        "uid": counters.next_id("inhouse"),
        "ts": _fmt_inhouse_ts(dt_utc),
        "user_id": identity["employee_id"],
        "model_name": "yavar-inhouse-7b",
        "tokens_in": 4000,
        "tokens_out": 600,
        "cached_tokens": 150,
        "cost_usd": None,
        "purpose": _pick_activity(rng),
        "project": _pick_project(rng),
        "accept": "yes",
        "latency": f"{rng.uniform(0.2, 3.5):.1f}s",
    }
    if kind == "negative_token_counts":
        payload["tokens_in"] = -payload["tokens_in"]
    elif kind == "unparseable_timestamp":
        payload["ts"] = "invalid-date-string"
    elif kind == "missing_identity":
        payload["user_id"] = None
    elif kind == "unknown_model":
        payload["model_name"] = rng.choice(UNKNOWN_MODEL_STRINGS)
    return payload


def generate(rng, people: list[dict], sprints: list[dict], pricing_rows: list[dict]) -> list[dict]:
    model_keys = sorted({r["model_key"] for r in pricing_rows})
    weights = _assign_person_weights(rng, people)

    planted = people[PLANTED_PERSON_INDEX]
    identity_pool = _build_identity_pool(people, weights)
    for entry in identity_pool:
        if entry["kind"] == "mapped" and entry["employee_id"] == planted["employee_id"]:
            entry["kind"] = "mapped_planted"

    sprint_by_number = {s["sprint_number"]: s for s in sprints}
    sprint_weight_pairs = _sprint_volume_weights(list(sprint_by_number.keys()))
    sprint_numbers = [n for n, _ in sprint_weight_pairs]
    sprint_weights = [w for _, w in sprint_weight_pairs]

    counters = _Counters()
    base_events: list[dict] = []

    identities = [e for e in identity_pool]
    identity_weights = [e["weight"] for e in identities]

    chosen_sprints = rng.choices(sprint_numbers, weights=sprint_weights, k=BASE_EVENT_COUNT)
    chosen_identities = rng.choices(identities, weights=identity_weights, k=BASE_EVENT_COUNT)

    for i in range(BASE_EVENT_COUNT):
        sprint_row = sprint_by_number[chosen_sprints[i]]
        identity = chosen_identities[i]
        _shape, _sprint_number, payload = _build_event(rng, counters, identity, sprint_row, model_keys)
        base_events.append(payload)

    # Exact duplicates: same id, identical payload, appended as separate rows.
    dup_count = round(DUPLICATE_RATE * len(base_events))
    duplicates = [copy.deepcopy(e) for e in rng.sample(base_events, dup_count)]

    # Defect rows: a few dozen unusable rows across >=4 defect classes
    # (plus two bonus categories exercising other business rules).
    defect_rows: list[dict] = []
    for kind, count in DEFECT_COUNTS.items():
        for _ in range(count):
            defect_rows.append(_build_defect_row(rng, counters, kind, identity_pool, sprints))

    all_events = base_events + duplicates + defect_rows
    rng.shuffle(all_events)
    return all_events
