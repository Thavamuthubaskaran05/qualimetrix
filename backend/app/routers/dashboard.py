"""Serving API — §2.7. Reads only from the pre-computed rollup tables, never
raw usage_events, so filtered dashboard queries stay fast regardless of how
large usage_events grows."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import CurrentUser, get_current_user, require_person_detail_scope, require_person_list_scope
from app.config import get_settings
from app.db.session import get_db
from app.models import Person, Sprint
from app.models.rollup import UNMAPPED_SQUAD, SprintPersonRollup, SprintRollup
from app.schemas.dashboard import (
    ActivityTokens,
    FilterOptions,
    KpiSummary,
    ModelBreakdownRow,
    PersonRow,
    SpendByModelPoint,
    TokenTrendPoint,
)
from app.services.filters import resolve_sprint_numbers

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


async def _common_filters(
    db: AsyncSession = Depends(get_db),
    sprint: int | None = Query(default=None),
    squad: str | None = Query(default=None),
    product: str | None = Query(default=None),
    since: date | None = Query(default=None),
    until: date | None = Query(default=None),
) -> dict:
    sprint_numbers = await resolve_sprint_numbers(db, sprint, since, until)
    return {"sprint_numbers": sprint_numbers, "squad": squad, "product": product}


def _sprint_product_conditions(model_cls, sprint_numbers: list[int] | None, product: str | None) -> list:
    conditions = []
    if sprint_numbers is not None:
        conditions.append(model_cls.sprint_number.in_(sprint_numbers))
    if product is not None:
        conditions.append(model_cls.product == product)
    return conditions


def _adoption_skew(costs: list[float]) -> float | None:
    vals = sorted(c for c in costs if c is not None)
    n = len(vals)
    if n == 0:
        return None
    median = statistics.median(vals)
    if median == 0:
        return None
    top_decile_n = max(1, math.ceil(n * 0.1))
    top_vals = vals[-top_decile_n:]
    mean_top = sum(top_vals) / len(top_vals)
    return mean_top / median


@router.get("/filters", response_model=FilterOptions)
async def get_filters(db: AsyncSession = Depends(get_db)):
    sprints = (await db.execute(select(Sprint).order_by(Sprint.sprint_number))).scalars().all()
    squads = (await db.execute(select(Person.squad).distinct().order_by(Person.squad))).scalars().all()
    products = (
        await db.execute(select(SprintRollup.product).distinct().where(SprintRollup.squad != UNMAPPED_SQUAD).order_by(SprintRollup.product))
    ).scalars().all()
    return FilterOptions(
        sprints=[{"sprint_number": s.sprint_number, "name": s.name, "start_date": s.start_date, "end_date": s.end_date} for s in sprints],
        squads=list(squads),
        products=list(products),
    )


@router.get("/kpis", response_model=KpiSummary)
async def get_kpis(filters: dict = Depends(_common_filters), db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    sprint_numbers, squad, product = filters["sprint_numbers"], filters["squad"], filters["product"]

    base_conditions = _sprint_product_conditions(SprintRollup, sprint_numbers, product)
    org_conditions = list(base_conditions)
    if squad is not None:
        org_conditions.append(SprintRollup.squad == squad)

    org_row = (
        await db.execute(
            select(
                func.coalesce(func.sum(SprintRollup.total_cost_usd), 0),
                func.coalesce(func.sum(SprintRollup.total_offered), 0),
                func.coalesce(func.sum(SprintRollup.total_accepted), 0),
            ).where(*org_conditions)
        )
    ).one()
    org_spend, total_offered, total_accepted = org_row
    avg_accept_rate = float(total_accepted) / float(total_offered) if total_offered else 0.0

    unmapped_conditions = list(base_conditions) + [SprintRollup.squad == UNMAPPED_SQUAD]
    unmapped_row = (
        await db.execute(
            select(
                func.coalesce(func.sum(SprintRollup.total_cost_usd), 0),
                func.coalesce(func.sum(SprintRollup.event_count), 0),
            ).where(*unmapped_conditions)
        )
    ).one()
    unmapped_spend, unmapped_events = unmapped_row

    person_conditions = _sprint_product_conditions(SprintPersonRollup, sprint_numbers, product)
    person_query = (
        select(SprintPersonRollup.person_id, func.sum(SprintPersonRollup.total_cost_usd).label("cost"))
        .join(Person, Person.id == SprintPersonRollup.person_id)
        .where(Person.is_active.is_(True), *person_conditions)
        .group_by(SprintPersonRollup.person_id)
    )
    if squad is not None:
        person_query = person_query.where(Person.squad == squad)

    person_totals = (await db.execute(person_query)).all()
    active_ai_users = len(person_totals)
    adoption_skew = _adoption_skew([float(c) for _, c in person_totals])

    if sprint_numbers is not None:
        num_sprints = len(sprint_numbers)
    else:
        num_sprints = (await db.execute(select(func.count()).select_from(Sprint))).scalar_one()
    budget_pace_pct = None
    if num_sprints:
        cap_total = settings.sprint_budget_cap_usd * num_sprints
        if cap_total > 0:
            budget_pace_pct = float(org_spend) / cap_total * 100

    return KpiSummary(
        org_spend_usd=float(org_spend),
        active_ai_users=active_ai_users,
        avg_accept_rate=avg_accept_rate,
        adoption_skew=adoption_skew,
        unmapped_spend_usd=float(unmapped_spend),
        unmapped_event_count=int(unmapped_events),
        budget_cap_usd=settings.sprint_budget_cap_usd,
        budget_pace_pct=budget_pace_pct,
    )


@router.get("/spend-by-model", response_model=list[SpendByModelPoint])
async def get_spend_by_model(filters: dict = Depends(_common_filters), db: AsyncSession = Depends(get_db)):
    sprint_numbers, squad, product = filters["sprint_numbers"], filters["squad"], filters["product"]
    conditions = _sprint_product_conditions(SprintRollup, sprint_numbers, product)
    if squad is not None:
        conditions.append(SprintRollup.squad == squad)

    rows = (
        await db.execute(
            select(
                SprintRollup.sprint_number,
                SprintRollup.model_key,
                SprintRollup.vendor,
                func.sum(SprintRollup.total_cost_usd).label("cost_usd"),
            )
            .where(*conditions)
            .group_by(SprintRollup.sprint_number, SprintRollup.model_key, SprintRollup.vendor)
            .order_by(SprintRollup.sprint_number)
        )
    ).all()
    return [SpendByModelPoint(sprint_number=r.sprint_number, model_key=r.model_key, vendor=r.vendor, cost_usd=float(r.cost_usd)) for r in rows]


@router.get("/token-trend", response_model=list[TokenTrendPoint])
async def get_token_trend(filters: dict = Depends(_common_filters), db: AsyncSession = Depends(get_db)):
    sprint_numbers, squad, product = filters["sprint_numbers"], filters["squad"], filters["product"]
    conditions = _sprint_product_conditions(SprintRollup, sprint_numbers, product)
    if squad is not None:
        conditions.append(SprintRollup.squad == squad)

    rows = (
        await db.execute(
            select(
                SprintRollup.sprint_number,
                func.sum(SprintRollup.total_billable_input).label("billable_input"),
                func.sum(SprintRollup.total_cached_input).label("cached_input"),
                func.sum(SprintRollup.total_output_tokens).label("output_tokens"),
            )
            .where(*conditions)
            .group_by(SprintRollup.sprint_number)
            .order_by(SprintRollup.sprint_number)
        )
    ).all()
    return [
        TokenTrendPoint(sprint_number=r.sprint_number, billable_input=r.billable_input, cached_input=r.cached_input, output_tokens=r.output_tokens)
        for r in rows
    ]


@router.get("/tokens-by-activity", response_model=list[ActivityTokens])
async def get_tokens_by_activity(filters: dict = Depends(_common_filters), db: AsyncSession = Depends(get_db)):
    sprint_numbers, squad, product = filters["sprint_numbers"], filters["squad"], filters["product"]
    conditions = _sprint_product_conditions(SprintRollup, sprint_numbers, product)
    if squad is not None:
        conditions.append(SprintRollup.squad == squad)

    rows = (
        await db.execute(
            select(
                SprintRollup.activity,
                func.sum(SprintRollup.total_tokens).label("total_tokens"),
                func.sum(SprintRollup.total_cost_usd).label("total_cost_usd"),
            )
            .where(*conditions)
            .group_by(SprintRollup.activity)
            .order_by(func.sum(SprintRollup.total_tokens).desc())
        )
    ).all()
    return [ActivityTokens(activity=r.activity, total_tokens=r.total_tokens, total_cost_usd=float(r.total_cost_usd)) for r in rows]


@router.get("/model-breakdown", response_model=list[ModelBreakdownRow])
async def get_model_breakdown(filters: dict = Depends(_common_filters), db: AsyncSession = Depends(get_db)):
    sprint_numbers, squad, product = filters["sprint_numbers"], filters["squad"], filters["product"]
    conditions = _sprint_product_conditions(SprintRollup, sprint_numbers, product)
    if squad is not None:
        conditions.append(SprintRollup.squad == squad)

    rows = (
        await db.execute(
            select(
                SprintRollup.model_key,
                SprintRollup.vendor,
                func.sum(SprintRollup.total_tokens).label("total_tokens"),
                func.sum(SprintRollup.request_count).label("request_count"),
                func.sum(SprintRollup.total_cost_usd).label("cost_usd"),
                func.sum(SprintRollup.total_latency_ms).label("total_latency_ms"),
                func.sum(SprintRollup.total_offered).label("total_offered"),
                func.sum(SprintRollup.total_accepted).label("total_accepted"),
            )
            .where(*conditions)
            .group_by(SprintRollup.model_key, SprintRollup.vendor)
            .order_by(func.sum(SprintRollup.total_cost_usd).desc())
        )
    ).all()

    result = []
    for r in rows:
        avg_latency = float(r.total_latency_ms) / r.request_count if r.request_count else None
        accept_rate = float(r.total_accepted) / r.total_offered if r.total_offered else None
        result.append(
            ModelBreakdownRow(
                model_key=r.model_key,
                vendor=r.vendor,
                total_tokens=r.total_tokens,
                request_count=r.request_count,
                cost_usd=float(r.cost_usd),
                avg_latency_ms=avg_latency,
                accept_rate=accept_rate,
            )
        )
    return result


async def _fetch_person_model_rows(db, sprint_numbers, product, squad, employee_id):
    """One row per (person, model) — summed across sprint/product server-side.

    An unfiltered call (all sprints, no squad) previously pulled every raw
    (sprint, person, model, product) rollup row — 8k+ at this dataset's
    size — and summed them in Python, which measured at a p95 of ~400ms on
    /dashboard/people, well over the spec's 200ms target
    (backend/scripts/bench_dashboard.py). Summation is associative, so
    grouping by (person, model) in SQL first and letting Postgres do the
    SUM collapses that to a few hundred rows over the wire with an
    identical result — _build_person_rows still sums whatever rows it's
    given, it just receives far fewer of them now.
    """
    conditions = _sprint_product_conditions(SprintPersonRollup, sprint_numbers, product)
    query = (
        select(
            Person.employee_id,
            Person.full_name,
            Person.role,
            Person.squad,
            SprintPersonRollup.model_key,
            func.sum(SprintPersonRollup.total_cost_usd).label("total_cost_usd"),
            func.sum(SprintPersonRollup.total_tokens).label("total_tokens"),
            func.sum(SprintPersonRollup.total_offered).label("total_offered"),
            func.sum(SprintPersonRollup.total_accepted).label("total_accepted"),
        )
        .join(Person, Person.id == SprintPersonRollup.person_id)
        .where(*conditions)
        .group_by(Person.employee_id, Person.full_name, Person.role, Person.squad, SprintPersonRollup.model_key)
    )
    if squad is not None:
        query = query.where(Person.squad == squad)
    if employee_id is not None:
        query = query.where(Person.employee_id == employee_id)
    return (await db.execute(query)).all()


def _build_person_rows(rows) -> list[PersonRow]:
    per_person: dict[str, dict] = {}
    for r in rows:
        agg = per_person.setdefault(
            r.employee_id,
            {"full_name": r.full_name, "role": r.role, "squad": r.squad, "cost": 0.0, "tokens": 0, "offered": 0, "accepted": 0, "models": defaultdict(int)},
        )
        agg["cost"] += float(r.total_cost_usd)
        agg["tokens"] += r.total_tokens
        agg["offered"] += r.total_offered
        agg["accepted"] += r.total_accepted
        agg["models"][r.model_key] += r.total_tokens

    result = []
    for employee_id, agg in per_person.items():
        top_model = max(agg["models"].items(), key=lambda kv: kv[1])[0] if agg["models"] else None
        accept_rate = agg["accepted"] / agg["offered"] if agg["offered"] else None
        result.append(
            PersonRow(
                employee_id=employee_id,
                full_name=agg["full_name"],
                role=agg["role"],
                squad=agg["squad"],
                top_model=top_model,
                total_tokens=agg["tokens"],
                cost_usd=agg["cost"],
                accept_rate=accept_rate,
            )
        )
    return result


@router.get("/people", response_model=list[PersonRow])
async def list_people(
    filters: dict = Depends(_common_filters),
    employee_id: str | None = Query(default=None),
    sort: str = Query(default="cost_usd"),
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    sprint_numbers, squad, product = filters["sprint_numbers"], filters["squad"], filters["product"]
    effective_employee_id, effective_squad = require_person_list_scope(current, employee_id, squad)

    rows = await _fetch_person_model_rows(db, sprint_numbers, product, effective_squad, effective_employee_id)
    people = _build_person_rows(rows)

    reverse = sort.startswith("-")
    field = sort.lstrip("-")
    if field in PersonRow.model_fields:
        people.sort(key=lambda p: (getattr(p, field) is None, getattr(p, field)), reverse=reverse)
    return people


@router.get("/people/{employee_id}", response_model=PersonRow)
async def get_person(
    employee_id: str,
    filters: dict = Depends(_common_filters),
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    target = (await db.execute(select(Person).where(Person.employee_id == employee_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="person not found")

    require_person_detail_scope(current, employee_id, target.squad)

    sprint_numbers, product = filters["sprint_numbers"], filters["product"]
    rows = await _fetch_person_model_rows(db, sprint_numbers, product, None, employee_id)
    people = _build_person_rows(rows)
    if not people:
        return PersonRow(
            employee_id=target.employee_id, full_name=target.full_name, role=target.role, squad=target.squad,
            top_model=None, total_tokens=0, cost_usd=0.0, accept_rate=None,
        )
    return people[0]
