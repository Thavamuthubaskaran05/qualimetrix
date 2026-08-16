"""Resolves the dashboard filter bar (sprint, squad, product, time range)
into a concrete list of sprint_numbers to query rollups for.

Rollups are sprint-grained (§2.5 "optionally finer grain" was not taken up —
see DECISIONS.md), so a "time range" filter is resolved to the set of
sprints whose [start_date, end_date] window overlaps the requested range,
not to day-level filtering within a sprint.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Sprint


async def resolve_sprint_numbers(
    db: AsyncSession,
    sprint: int | None,
    since: date | None,
    until: date | None,
) -> list[int] | None:
    """Returns None to mean "no sprint restriction" (all known sprints)."""
    if sprint is not None:
        return [sprint]
    if since is None and until is None:
        return None

    query = select(Sprint.sprint_number)
    if since is not None:
        query = query.where(Sprint.end_date >= since)
    if until is not None:
        query = query.where(Sprint.start_date <= until)
    rows = (await db.execute(query)).scalars().all()
    return list(rows)
