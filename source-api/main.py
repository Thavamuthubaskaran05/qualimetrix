"""QualiMetrix vendor usage source — Part 1 of the spec.

Serves the generator's output over HTTP per the contract in
REQUIREMENTS.md §3. Deliberately flaky (toggle via QM_FAULT_INJECTION_ENABLED)
so the ingestion backend has something real to survive.
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException, Query, Response

import data_loader
import fault_injection

DATA_DIR = os.environ.get("QM_DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
SOURCE_TOKEN = os.environ.get("QM_SOURCE_TOKEN", "dev-source-token")

DEFAULT_LIMIT = 200
MAX_LIMIT = 500

STATE: dict = {}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    STATE["store"] = data_loader.load(os.path.abspath(DATA_DIR))
    STATE["faults"] = fault_injection.from_env()
    yield


app = FastAPI(title="QualiMetrix Source API", lifespan=lifespan)


def _require_auth(authorization: str | None) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if token != SOURCE_TOKEN:
        raise HTTPException(status_code=401, detail="invalid bearer token")


def _event_dt(event: dict) -> datetime | None:
    try:
        if "created_at" in event:
            return datetime.fromisoformat(event["created_at"].replace("Z", "+00:00"))
        if "timestamp" in event and isinstance(event["timestamp"], (int, float)):
            return datetime.fromtimestamp(event["timestamp"], tz=timezone.utc)
        if "ts" in event:
            return datetime.strptime(event["ts"], "%Y-%m-%d %H:%M:%S%z")
    except (ValueError, TypeError, KeyError):
        return None
    return None


def _since_ge(event: dict, since_dt: datetime) -> bool:
    dt = _event_dt(event)
    if dt is None:
        return True  # can't parse -> don't drop it, let the backend's validator handle it
    return dt >= since_dt


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/v1/reference/people")
def reference_people(authorization: str | None = Header(default=None)):
    _require_auth(authorization)
    return Response(content=STATE["store"].people_csv, media_type="text/csv")


@app.get("/v1/reference/sprints")
def reference_sprints(authorization: str | None = Header(default=None)):
    _require_auth(authorization)
    return Response(content=STATE["store"].sprints_csv, media_type="text/csv")


@app.get("/v1/reference/pricing")
def reference_pricing(authorization: str | None = Header(default=None)):
    _require_auth(authorization)
    return Response(content=STATE["store"].pricing_csv, media_type="text/csv")


@app.get("/v1/usage/events")
def usage_events(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=DEFAULT_LIMIT),
    since: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
):
    _require_auth(authorization)

    limit = max(1, min(limit, MAX_LIMIT))
    offset = 0
    if cursor is not None:
        try:
            offset = int(cursor)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid cursor")
        if offset < 0:
            raise HTTPException(status_code=400, detail="invalid cursor")

    cursor_key = cursor if cursor is not None else "0"
    fault = STATE["faults"].evaluate(cursor_key)

    if fault["status"] == fault_injection.STATUS_FAIL_500:
        raise HTTPException(status_code=500, detail="transient upstream error, retry")
    if fault["status"] == fault_injection.STATUS_RATE_LIMITED:
        raise HTTPException(
            status_code=429,
            detail="rate limited",
            headers={"Retry-After": str(fault["retry_after"])},
        )
    if fault["status"] == fault_injection.STATUS_SLOW:
        time.sleep(fault["delay"])

    all_events = STATE["store"].events
    page = list(all_events[offset : offset + limit])

    if fault["replay_tail"] and offset > 0:
        page = [all_events[offset - 1]] + page

    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
            page = [e for e in page if _since_ge(e, since_dt)]
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid since")

    next_offset = offset + limit
    has_more = next_offset < len(all_events)
    next_cursor = str(next_offset) if has_more else None

    return {"data": page, "next_cursor": next_cursor, "has_more": has_more}
