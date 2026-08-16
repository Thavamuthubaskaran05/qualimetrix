"""Sync control — §2.4 "non-blocking" / §2.8 integrations page.

POST /sync returns immediately with a run id; the actual pull runs as a
background asyncio task. `GET /sync/{id}` is what the frontend polls.
"""
from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import get_db
from app.models import QuarantineRow, SyncRun
from app.models.sync_run import STATUS_FAILED, STATUS_RUNNING
from app.schemas.sync import ReferenceSyncResponse, SyncListItem, SyncStartResponse, SyncStatusResponse
from app.services import ingestion, reference_sync
from app.services.source_client import SourceClient

router = APIRouter(prefix="/sync", tags=["sync"])

# In-process registry so a second POST /sync while one is already running
# in *this* process doesn't spawn a duplicate task. Resumability across
# process restarts is handled separately, via the sync_runs row itself.
_active_task: asyncio.Task | None = None
_active_run_id: uuid.UUID | None = None


@router.post("", response_model=SyncStartResponse, status_code=202)
async def start_sync(db: AsyncSession = Depends(get_db)):
    global _active_task, _active_run_id

    if _active_task is not None and not _active_task.done():
        return SyncStartResponse(id=_active_run_id, status=STATUS_RUNNING)

    latest = (await db.execute(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(1))).scalar_one_or_none()

    if latest is not None and latest.status in (STATUS_RUNNING, STATUS_FAILED):
        run = latest
        run.status = STATUS_RUNNING
        run.finished_at = None
        run.last_error = None
        await db.commit()
        await db.refresh(run)
    else:
        run = SyncRun()
        db.add(run)
        await db.commit()
        await db.refresh(run)

    _active_run_id = run.id
    _active_task = asyncio.create_task(ingestion.run_sync(run.id))

    return SyncStartResponse(id=run.id, status=STATUS_RUNNING)


@router.post("/reference", response_model=ReferenceSyncResponse)
async def sync_reference_only(db: AsyncSession = Depends(get_db)):
    """Pulls just people/sprints/pricing from the source API — no events.

    Exists so a fresh install can get `people` populated (and therefore
    make the dev login work) in a couple of seconds, without waiting on a
    full event sync. Still goes through the real source API contract, not
    a hardcoded fixture — see DECISIONS.md for why a static seeder would
    be wrong here (the spec explicitly allows grading against a different,
    contract-compatible source).
    """
    settings = get_settings()
    client = SourceClient(settings.provider_base_url, settings.provider_token)
    try:
        people_csv = await client.get_reference_csv("people")
        sprints_csv = await client.get_reference_csv("sprints")
        pricing_csv = await client.get_reference_csv("pricing")
        people_count = await reference_sync.sync_people(db, people_csv)
        sprints_count = await reference_sync.sync_sprints(db, sprints_csv)
        pricing_count = await reference_sync.sync_pricing(db, pricing_csv)
    finally:
        await client.aclose()

    return ReferenceSyncResponse(people=people_count, sprints=sprints_count, pricing=pricing_count)


@router.get("/{run_id}", response_model=SyncStatusResponse)
async def get_sync_status(run_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    run = await db.get(SyncRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="sync run not found")

    reason_rows = (await db.execute(select(QuarantineRow.reason, func.count()).group_by(QuarantineRow.reason))).all()
    quarantined_by_reason = {reason: count for reason, count in reason_rows}

    duration_seconds = None
    if run.finished_at is not None:
        duration_seconds = (run.finished_at - run.started_at).total_seconds()

    return SyncStatusResponse(
        id=run.id,
        status=run.status,
        next_cursor=run.next_cursor,
        started_at=run.started_at,
        finished_at=run.finished_at,
        events_fetched=run.events_fetched,
        duplicates_dropped=run.duplicates_dropped,
        valid_ingested=run.valid_ingested,
        quarantined=run.quarantined,
        quarantined_by_reason=quarantined_by_reason,
        last_error=run.last_error,
        duration_seconds=duration_seconds,
    )


@router.get("", response_model=list[SyncListItem])
async def list_syncs(db: AsyncSession = Depends(get_db), limit: int = 20):
    rows = (await db.execute(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(limit))).scalars().all()
    return list(rows)
