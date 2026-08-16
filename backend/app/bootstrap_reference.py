"""Auto-loads people/sprints/pricing on API container startup, so the dev
login (which looks up a person by email — see app/routers/auth.py) works
the moment the stack is up, with no manual first-time step. Runs once per
container start, right after migrations and before uvicorn starts serving
(see backend/Dockerfile's CMD).

Idempotent (reference_sync does upserts), so re-running this on every
container restart is harmless and just picks up any reference-data changes
from the source. If the source API isn't reachable yet, this logs and
gives up rather than blocking API startup — the frontend's login page still
has a manual "Load reference data" fallback (POST /sync/reference) for
that case.
"""
from __future__ import annotations

import asyncio
import logging

from app.config import get_settings
from app.db.session import SessionLocal
from app.services import reference_sync
from app.services.source_client import SourceClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bootstrap_reference")


async def main() -> None:
    settings = get_settings()
    client = SourceClient(settings.provider_base_url, settings.provider_token)
    try:
        people_csv = await client.get_reference_csv("people")
        sprints_csv = await client.get_reference_csv("sprints")
        pricing_csv = await client.get_reference_csv("pricing")
    except Exception:
        logger.exception("bootstrap: could not fetch reference data from source API, skipping")
        return
    finally:
        await client.aclose()

    async with SessionLocal() as db:
        people_count = await reference_sync.sync_people(db, people_csv)
        sprints_count = await reference_sync.sync_sprints(db, sprints_csv)
        pricing_count = await reference_sync.sync_pricing(db, pricing_csv)

    logger.info("bootstrap: loaded %d people, %d sprints, %d pricing rows", people_count, sprints_count, pricing_count)


if __name__ == "__main__":
    asyncio.run(main())
