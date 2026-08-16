"""Deterministic per-cursor fault plan for the source API.

Not usage data — this is metadata the **source-api** process consumes to
decide how a given page (identified by its cursor string) misbehaves. Pure
function of (cursor, seed): same cursor always gets the same fault plan on
every run, which is what makes "same cursor fails the same way every run"
possible without persisting any state at generation time.

The source-api still has to track *how many times* a given cursor has been
requested in-process (to know when a fail-then-succeed cursor should stop
failing) — that counter is inherently runtime state and lives in
`source-api/fault_injection.py`, not here.
"""
from __future__ import annotations

import hashlib

FAULT_NONE = "none"
FAULT_FAIL_THEN_SUCCEED = "fail_then_succeed"
FAULT_RATE_LIMITED = "rate_limited"
FAULT_SLOW = "slow"
FAULT_REPLAY_TAIL = "replay_tail"

# Roughly: 6% transient 500s, 5% rate-limited, 8% slow, 4% replay-tail,
# remaining ~77% clean. Any single cursor gets exactly one fault type.
BUCKET_RATES = [
    (FAULT_FAIL_THEN_SUCCEED, 0.06),
    (FAULT_RATE_LIMITED, 0.05),
    (FAULT_SLOW, 0.08),
    (FAULT_REPLAY_TAIL, 0.04),
]


def _digest(cursor: str, seed: int) -> bytes:
    return hashlib.sha256(f"{seed}:{cursor}".encode("utf-8")).digest()


def fault_plan(cursor: str, seed: int) -> dict:
    digest = _digest(cursor, seed)
    bucket_val = int.from_bytes(digest[:4], "big") / 0xFFFFFFFF

    upto = 0.0
    fault_type = FAULT_NONE
    for name, rate in BUCKET_RATES:
        upto += rate
        if bucket_val < upto:
            fault_type = name
            break

    if fault_type == FAULT_NONE:
        return {"type": FAULT_NONE}

    if fault_type == FAULT_FAIL_THEN_SUCCEED:
        # Fails on the first 1 or 2 attempts, succeeds from then on.
        fail_attempts = 1 + (digest[4] % 2)
        return {"type": fault_type, "fail_attempts": fail_attempts}

    if fault_type == FAULT_RATE_LIMITED:
        retry_after_seconds = 1 + (digest[5] % 3)  # 1..3s
        return {"type": fault_type, "retry_after_seconds": retry_after_seconds}

    if fault_type == FAULT_SLOW:
        delay_seconds = 1.0 + (digest[6] % 20) / 10.0  # 1.0..2.9s
        return {"type": fault_type, "delay_seconds": delay_seconds}

    # replay_tail: no extra parameters, source-api re-sends the previous
    # page's last event alongside this page's own events.
    return {"type": fault_type}
