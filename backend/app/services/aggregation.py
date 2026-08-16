"""Sprint-level rollups — §2.5/§2.6. Full recompute + UPSERT per grain, which
is what makes "re-aggregating an already-computed sprint safe" trivially
true: a rollup row's numbers are always freshly derived from usage_events,
never incremented, so a late-arriving event just changes what the next
recompute produces for that grain.

At this dataset's scale (50k rows) a full-table recompute on every sync is
cheap. `sprint_numbers` lets a caller scope the recompute to just the
sprints touched by a run — the shape you'd want at 50M rows, where
recomputing every sprint on every sync would not be cheap.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Model, Person, UsageEvent
from app.models.rollup import UNMAPPED_SQUAD, SprintPersonRollup, SprintRollup

# asyncpg caps a single query at 32767 bound parameters. Batch multi-row
# upserts so a wide rollup table with many groups (sprint x squad x product
# x model x activity, in the thousands) can't blow past that limit.
_UPSERT_BATCH_SIZE = 1000


def _chunked(rows: list[dict], size: int):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


async def _upsert_batches(db: AsyncSession, table, values: list[dict], index_elements: list[str], update_cols: list[str]) -> None:
    for batch in _chunked(values, _UPSERT_BATCH_SIZE):
        stmt = pg_insert(table).values(batch)
        stmt = stmt.on_conflict_do_update(
            index_elements=index_elements,
            set_={col: getattr(stmt.excluded, col) for col in update_cols},
        )
        await db.execute(stmt)


async def recompute_all_rollups(db: AsyncSession, sprint_numbers: list[int] | None = None) -> None:
    await _recompute_sprint_rollups(db, sprint_numbers)
    await _recompute_sprint_person_rollups(db, sprint_numbers)
    await db.commit()


async def _recompute_sprint_rollups(db: AsyncSession, sprint_numbers: list[int] | None) -> None:
    squad_expr = func.coalesce(Person.squad, UNMAPPED_SQUAD).label("squad")
    query = (
        select(
            UsageEvent.sprint_number,
            squad_expr,
            UsageEvent.product,
            UsageEvent.model_key,
            Model.vendor,
            UsageEvent.activity,
            func.sum(UsageEvent.cost_usd).label("total_cost_usd"),
            func.sum(UsageEvent.billable_input).label("total_billable_input"),
            func.sum(UsageEvent.cached_input).label("total_cached_input"),
            func.sum(UsageEvent.output_tokens).label("total_output_tokens"),
            func.sum(UsageEvent.total_tokens).label("total_tokens"),
            func.sum(UsageEvent.offered).label("total_offered"),
            func.sum(UsageEvent.accepted).label("total_accepted"),
            func.sum(func.coalesce(UsageEvent.latency_ms, 0)).label("total_latency_ms"),
            func.count().filter(UsageEvent.latency_ms.is_not(None)).label("request_count"),
            func.count().label("event_count"),
        )
        .outerjoin(Person, Person.id == UsageEvent.person_id)
        .join(Model, Model.model_key == UsageEvent.model_key)
        .group_by(UsageEvent.sprint_number, squad_expr, UsageEvent.product, UsageEvent.model_key, Model.vendor, UsageEvent.activity)
    )
    if sprint_numbers is not None:
        query = query.where(UsageEvent.sprint_number.in_(sprint_numbers))

    rows = (await db.execute(query)).mappings().all()
    if not rows:
        return

    table = SprintRollup.__table__
    values = [dict(r) for r in rows]
    await _upsert_batches(
        db,
        table,
        values,
        index_elements=["sprint_number", "squad", "product", "model_key", "activity"],
        update_cols=[
            "vendor",
            "total_cost_usd",
            "total_billable_input",
            "total_cached_input",
            "total_output_tokens",
            "total_tokens",
            "total_offered",
            "total_accepted",
            "total_latency_ms",
            "request_count",
            "event_count",
        ],
    )


async def _recompute_sprint_person_rollups(db: AsyncSession, sprint_numbers: list[int] | None) -> None:
    query = (
        select(
            UsageEvent.sprint_number,
            UsageEvent.person_id,
            UsageEvent.model_key,
            UsageEvent.product,
            func.sum(UsageEvent.cost_usd).label("total_cost_usd"),
            func.sum(UsageEvent.billable_input).label("total_billable_input"),
            func.sum(UsageEvent.cached_input).label("total_cached_input"),
            func.sum(UsageEvent.output_tokens).label("total_output_tokens"),
            func.sum(UsageEvent.total_tokens).label("total_tokens"),
            func.sum(UsageEvent.offered).label("total_offered"),
            func.sum(UsageEvent.accepted).label("total_accepted"),
            func.count().label("event_count"),
        )
        .where(UsageEvent.person_id.is_not(None))
        .group_by(UsageEvent.sprint_number, UsageEvent.person_id, UsageEvent.model_key, UsageEvent.product)
    )
    if sprint_numbers is not None:
        query = query.where(UsageEvent.sprint_number.in_(sprint_numbers))

    rows = (await db.execute(query)).mappings().all()
    if not rows:
        return

    table = SprintPersonRollup.__table__
    values = [dict(r) for r in rows]
    await _upsert_batches(
        db,
        table,
        values,
        index_elements=["sprint_number", "person_id", "model_key", "product"],
        update_cols=[
            "total_cost_usd",
            "total_billable_input",
            "total_cached_input",
            "total_output_tokens",
            "total_tokens",
            "total_offered",
            "total_accepted",
            "event_count",
        ],
    )
