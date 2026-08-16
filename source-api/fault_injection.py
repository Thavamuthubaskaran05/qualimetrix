"""Stateful wrapper around the generator's pure `faults.fault_plan`.

`fault_plan` is a deterministic function of (cursor, seed). What it can't
know by itself is how many times a given cursor has already been requested
in this process's lifetime — that's what turns a "fail on first attempt,
then succeed" plan into an actual recoverable failure instead of a
permanent one. That attempt counter is the only runtime state here.
"""
from __future__ import annotations

import os

import faults

STATUS_OK = "ok"
STATUS_FAIL_500 = "fail_500"
STATUS_RATE_LIMITED = "rate_limited"
STATUS_SLOW = "slow"


class FaultInjector:
    def __init__(self, enabled: bool, seed: int):
        self.enabled = enabled
        self.seed = seed
        self._attempts: dict[str, int] = {}

    def evaluate(self, cursor_key: str) -> dict:
        """Returns {"status": ..., "retry_after": int|None, "delay": float|None, "replay_tail": bool}."""
        result = {"status": STATUS_OK, "retry_after": None, "delay": None, "replay_tail": False}
        if not self.enabled:
            return result

        plan = faults.fault_plan(cursor_key, self.seed)
        ftype = plan["type"]

        if ftype == faults.FAULT_NONE:
            return result

        if ftype == faults.FAULT_FAIL_THEN_SUCCEED:
            n = self._attempts.get(cursor_key, 0) + 1
            self._attempts[cursor_key] = n
            if n <= plan["fail_attempts"]:
                result["status"] = STATUS_FAIL_500
            return result

        if ftype == faults.FAULT_RATE_LIMITED:
            n = self._attempts.get(cursor_key, 0) + 1
            self._attempts[cursor_key] = n
            if n == 1:
                result["status"] = STATUS_RATE_LIMITED
                result["retry_after"] = plan["retry_after_seconds"]
            return result

        if ftype == faults.FAULT_SLOW:
            result["status"] = STATUS_SLOW
            result["delay"] = plan["delay_seconds"]
            return result

        if ftype == faults.FAULT_REPLAY_TAIL:
            result["replay_tail"] = True
            return result

        return result


def from_env() -> FaultInjector:
    enabled = os.environ.get("QM_FAULT_INJECTION_ENABLED", "true").strip().lower() != "false"
    seed = int(os.environ.get("QM_SEED", "42"))
    return FaultInjector(enabled=enabled, seed=seed)
