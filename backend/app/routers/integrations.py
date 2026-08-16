"""Integrations page — §2.8. AI Usage Provider is live (backed by real
sync_runs); Jira/GitHub/CI are static "not configured" cards, out of scope
per §5."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import SyncRun
from app.schemas.integrations import ConnectorCard

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("", response_model=list[ConnectorCard])
async def list_integrations(db: AsyncSession = Depends(get_db)):
    latest = (await db.execute(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(1))).scalar_one_or_none()

    ai_usage_card = ConnectorCard(
        name="AI Usage Provider",
        connected=True,
        live=True,
        last_sync_at=latest.finished_at or latest.started_at if latest else None,
        last_sync_outcome=latest.status if latest else None,
    )

    return [
        ai_usage_card,
        ConnectorCard(name="Jira", connected=False, live=False),
        ConnectorCard(name="GitHub", connected=False, live=False),
        ConnectorCard(name="CI", connected=False, live=False),
    ]
