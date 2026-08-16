"""Sync orchestration — §2.4. Non-blocking (run as an asyncio task), resumable
(checkpoints `next_cursor` on the sync_runs row after every page), idempotent
(dedupes via DB-level ON CONFLICT DO NOTHING on `source_event_id`)."""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import SessionLocal
from app.models import Model, Person, PricingRate, QuarantineRow, Sprint, SyncRun, UsageEvent
from app.models.sync_run import STATUS_FAILED, STATUS_RUNNING, STATUS_SUCCEEDED
from app.services import aggregation, normalization, reference_sync
from app.services.pricing_resolution import RateLite, compute_cost, resolve_rate
from app.services.source_client import SourceClient

logger = logging.getLogger(__name__)

PAGE_LIMIT = 500


async def run_sync(run_id) -> None:
    settings = get_settings()
    async with SessionLocal() as db:
        run = await db.get(SyncRun, run_id)
        if run is None:
            logger.error("sync run %s not found", run_id)
            return

        client = SourceClient(settings.provider_base_url, settings.provider_token)
        try:
            people_csv = await client.get_reference_csv("people")
            sprints_csv = await client.get_reference_csv("sprints")
            pricing_csv = await client.get_reference_csv("pricing")
            await reference_sync.sync_people(db, people_csv)
            await reference_sync.sync_sprints(db, sprints_csv)
            await reference_sync.sync_pricing(db, pricing_csv)

            sprints = list((await db.execute(select(Sprint))).scalars().all())
            people_list = list((await db.execute(select(Person))).scalars().all())
            people_by_email = {p.email: p for p in people_list}
            people_by_empid = {p.employee_id: p for p in people_list}

            pricing_rows = list((await db.execute(select(PricingRate))).scalars().all())
            rates_by_model: dict[str, list[RateLite]] = defaultdict(list)
            for r in pricing_rows:
                rates_by_model[r.model_key].append(
                    RateLite(r.effective_from, r.input_usd_per_mtok, r.output_usd_per_mtok, r.cached_input_usd_per_mtok)
                )

            cursor = run.next_cursor
            while True:
                page = await client.get_events_page(cursor=cursor, limit=PAGE_LIMIT)
                raw_events = page["data"]
                run.events_fetched += len(raw_events)

                valid_rows: list[dict] = []
                quarantine_rows: list[dict] = []

                for raw in raw_events:
                    source_event_id = normalization.extract_source_event_id(raw)
                    processed = normalization.parse_and_validate(raw, source_event_id)

                    if processed.quarantine_reason:
                        quarantine_rows.append(
                            {
                                "source_event_id": source_event_id,
                                "reason": processed.quarantine_reason,
                                "raw_payload": raw,
                            }
                        )
                        continue

                    parsed = processed.parsed
                    sprint_number = normalization.resolve_sprint(parsed.occurred_at, sprints)
                    if sprint_number is None:
                        quarantine_rows.append(
                            {
                                "source_event_id": source_event_id,
                                "reason": normalization.REASON_UNPARSEABLE_TIMESTAMP,
                                "raw_payload": raw,
                            }
                        )
                        continue

                    rate = resolve_rate(rates_by_model.get(processed.canonical_model, []), parsed.occurred_at.date())
                    if rate is None:
                        # Defensive fallback: every canonical model in this dataset has a
                        # baseline price effective before sprint 6, so this should be
                        # unreachable. If it happens, treat like an unpriceable model.
                        quarantine_rows.append(
                            {
                                "source_event_id": source_event_id,
                                "reason": normalization.REASON_UNKNOWN_MODEL,
                                "raw_payload": raw,
                            }
                        )
                        continue

                    if parsed.identity_kind == "email":
                        person = people_by_email.get(parsed.raw_identity)
                    else:
                        person = people_by_empid.get(parsed.raw_identity)

                    cost = compute_cost(parsed.billable_input, parsed.cached_input, parsed.output_tokens, rate)
                    total_tokens = parsed.billable_input + parsed.cached_input + parsed.output_tokens

                    valid_rows.append(
                        {
                            "source_event_id": source_event_id,
                            "source_shape": parsed.shape,
                            "occurred_at": parsed.occurred_at,
                            "sprint_number": sprint_number,
                            "person_id": person.id if person else None,
                            "raw_identity": parsed.raw_identity,
                            "model_key": processed.canonical_model,
                            "billable_input": parsed.billable_input,
                            "cached_input": parsed.cached_input,
                            "output_tokens": parsed.output_tokens,
                            "total_tokens": total_tokens,
                            "cost_usd": cost,
                            "activity": normalization.canonicalize_activity(parsed.raw_activity),
                            "product": normalization.canonicalize_product(parsed.raw_project),
                            "offered": parsed.offered,
                            "accepted": parsed.accepted,
                            "latency_ms": parsed.latency_ms,
                            "raw_payload": raw,
                        }
                    )

                inserted_valid = await _bulk_insert_ignore_conflicts(db, UsageEvent, valid_rows, "source_event_id")
                inserted_quarantine = await _bulk_insert_ignore_conflicts(db, QuarantineRow, quarantine_rows, "source_event_id")

                run.valid_ingested += inserted_valid
                run.quarantined += inserted_quarantine
                run.duplicates_dropped += (len(valid_rows) - inserted_valid) + (len(quarantine_rows) - inserted_quarantine)

                cursor = page["next_cursor"]
                run.next_cursor = cursor
                await db.commit()

                if not page["has_more"]:
                    break

            await aggregation.recompute_all_rollups(db)

            run.status = STATUS_SUCCEEDED
            run.finished_at = datetime.now(timezone.utc)
            await db.commit()

        except Exception as exc:  # noqa: BLE001 - report to sync_runs, don't crash the process
            logger.exception("sync run %s failed", run_id)
            run.status = STATUS_FAILED
            run.last_error = str(exc)[:1000]
            run.finished_at = datetime.now(timezone.utc)
            await db.commit()
        finally:
            await client.aclose()


async def _bulk_insert_ignore_conflicts(db: AsyncSession, model, rows: list[dict], conflict_col: str) -> int:
    if not rows:
        return 0
    table = model.__table__
    stmt = pg_insert(table).values(rows).on_conflict_do_nothing(index_elements=[conflict_col]).returning(table.c.id)
    result = await db.execute(stmt)
    return len(result.fetchall())
