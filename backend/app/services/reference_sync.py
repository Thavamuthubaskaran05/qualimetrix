"""Loads people/sprints/pricing from the source API's CSV endpoints and
upserts them into local tables. Run at the start of every sync so new
hires / repricing show up without a separate manual step."""
from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Model, Person, PricingRate, Sprint


def _read_csv(csv_bytes: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8"))))


async def sync_people(db: AsyncSession, csv_bytes: bytes) -> int:
    rows = _read_csv(csv_bytes)
    for row in rows:
        stmt = pg_insert(Person).values(
            employee_id=row["employee_id"],
            email=row["email"],
            full_name=row["full_name"],
            role=row["role"],
            squad=row["squad"],
            primary_product=row["primary_product"],
            is_active=row["is_active"].strip().lower() == "true",
            dashboard_role=row["dashboard_role"],
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["employee_id"],
            set_={
                "email": stmt.excluded.email,
                "full_name": stmt.excluded.full_name,
                "role": stmt.excluded.role,
                "squad": stmt.excluded.squad,
                "primary_product": stmt.excluded.primary_product,
                "is_active": stmt.excluded.is_active,
                "dashboard_role": stmt.excluded.dashboard_role,
            },
        )
        await db.execute(stmt)
    await db.commit()
    return len(rows)


async def sync_sprints(db: AsyncSession, csv_bytes: bytes) -> int:
    rows = _read_csv(csv_bytes)
    for row in rows:
        stmt = pg_insert(Sprint).values(
            sprint_number=int(row["sprint_number"]),
            name=row["name"],
            start_date=date.fromisoformat(row["start_date"]),
            end_date=date.fromisoformat(row["end_date"]),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["sprint_number"],
            set_={"name": stmt.excluded.name, "start_date": stmt.excluded.start_date, "end_date": stmt.excluded.end_date},
        )
        await db.execute(stmt)
    await db.commit()
    return len(rows)


async def sync_pricing(db: AsyncSession, csv_bytes: bytes) -> int:
    rows = _read_csv(csv_bytes)

    seen_models: dict[str, str] = {}
    for row in rows:
        seen_models[row["model_key"]] = row["vendor"]
    for model_key, vendor in seen_models.items():
        stmt = pg_insert(Model).values(model_key=model_key, vendor=vendor)
        stmt = stmt.on_conflict_do_update(index_elements=["model_key"], set_={"vendor": stmt.excluded.vendor})
        await db.execute(stmt)

    for row in rows:
        stmt = pg_insert(PricingRate).values(
            model_key=row["model_key"],
            input_usd_per_mtok=float(row["input_usd_per_mtok"]),
            output_usd_per_mtok=float(row["output_usd_per_mtok"]),
            cached_input_usd_per_mtok=float(row["cached_input_usd_per_mtok"]),
            effective_from=date.fromisoformat(row["effective_from"]),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["model_key", "effective_from"],
            set_={
                "input_usd_per_mtok": stmt.excluded.input_usd_per_mtok,
                "output_usd_per_mtok": stmt.excluded.output_usd_per_mtok,
                "cached_input_usd_per_mtok": stmt.excluded.cached_input_usd_per_mtok,
            },
        )
        await db.execute(stmt)
    await db.commit()
    return len(rows)
