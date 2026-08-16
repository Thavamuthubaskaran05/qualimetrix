"""DB-backed rollup tests — §2.5/§2.6/§5.5/§5.7. The other tests in this
suite mock nothing but also touch no database (see README's "Tests"
section); these three exercise the parts of aggregation.py that genuinely
can't be verified without a real Postgres: the ON CONFLICT DO UPDATE upsert
that makes re-aggregation idempotent, and the structural (not filtered)
exclusion of unmapped identities from the per-person rollup.

Requires Postgres reachable at QM_TEST_DATABASE_URL (defaults to
postgresql+asyncpg://postgres:postgres@localhost:5432/qualimetrix_test,
i.e. the same server docker-compose's `db` exposes on localhost:5432).
Automatically skipped if that isn't reachable - see conftest.py.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select

from app.models import Model, Person, Sprint, UsageEvent
from app.models.rollup import UNMAPPED_SQUAD, SprintPersonRollup, SprintRollup
from app.services.aggregation import recompute_all_rollups
from tests.conftest import TEST_DB_AVAILABLE

pytestmark = pytest.mark.skipif(not TEST_DB_AVAILABLE, reason="no Postgres reachable at QM_TEST_DATABASE_URL")


async def _seed_reference_data(session):
    session.add(Sprint(sprint_number=12, name="Sprint 12", start_date=date(2026, 7, 27), end_date=date(2026, 8, 9)))
    session.add(Model(model_key="claude-sonnet-4-5", vendor="Anthropic"))
    session.add(
        Person(
            employee_id="emp_0001",
            email="a@qualimetrix.io",
            full_name="A One",
            role="Developer",
            squad="Atlas",
            primary_product="Atlas Core",
            is_active=True,
            dashboard_role="member",
        )
    )
    await session.commit()
    return (await session.execute(select(Person).where(Person.employee_id == "emp_0001"))).scalar_one()


def _event(**overrides) -> UsageEvent:
    base = dict(
        source_shape="anthropic",
        occurred_at=datetime(2026, 8, 1, 12, 0, tzinfo=timezone.utc),
        sprint_number=12,
        person_id=None,
        raw_identity=None,
        model_key="claude-sonnet-4-5",
        billable_input=1000,
        cached_input=0,
        output_tokens=200,
        total_tokens=1200,
        cost_usd=1.5,
        activity="Code generation",
        product="atlas-core",
        offered=1,
        accepted=1,
        latency_ms=800,
        raw_payload={},
    )
    base.update(overrides)
    return UsageEvent(**base)


class TestWeightedAcceptRateAtRollupLevel:
    async def test_rollup_sums_offered_and_accepted_not_per_event_ratios(self, db_session):
        person = await _seed_reference_data(db_session)

        # 3 offered/1 accepted, then 1 offered/1 accepted. A naive average
        # of per-event rates would give (1/3 + 1/1) / 2 = 0.667; the spec's
        # SUM(accepted)/SUM(offered) gives (1+1)/(3+1) = 0.5.
        db_session.add_all(
            [
                _event(source_event_id="e1", person_id=person.id, offered=3, accepted=1),
                _event(source_event_id="e2", person_id=person.id, offered=1, accepted=1),
            ]
        )
        await db_session.commit()

        await recompute_all_rollups(db_session, sprint_numbers=[12])

        rollup = (
            await db_session.execute(select(SprintPersonRollup).where(SprintPersonRollup.person_id == person.id))
        ).scalar_one()
        assert rollup.total_offered == 4
        assert rollup.total_accepted == 2
        weighted_rate = rollup.total_accepted / rollup.total_offered
        assert weighted_rate == pytest.approx(0.5)
        assert weighted_rate != pytest.approx((1 / 3 + 1 / 1) / 2)


class TestIdempotentReaggregation:
    async def test_running_recompute_twice_does_not_double_totals(self, db_session):
        person = await _seed_reference_data(db_session)
        db_session.add(_event(source_event_id="e1", person_id=person.id, cost_usd=2.5, total_tokens=1500))
        await db_session.commit()

        await recompute_all_rollups(db_session, sprint_numbers=[12])
        await recompute_all_rollups(db_session, sprint_numbers=[12])  # simulates a second sync run

        rollups = (
            await db_session.execute(select(SprintPersonRollup).where(SprintPersonRollup.person_id == person.id))
        ).scalars().all()
        assert len(rollups) == 1
        assert float(rollups[0].total_cost_usd) == pytest.approx(2.5)
        assert rollups[0].event_count == 1

    async def test_late_arriving_event_updates_existing_rollup_row_in_place(self, db_session):
        person = await _seed_reference_data(db_session)
        db_session.add(_event(source_event_id="e1", person_id=person.id, cost_usd=1.0))
        await db_session.commit()
        await recompute_all_rollups(db_session, sprint_numbers=[12])

        # A "late" event for the same grain arrives and gets ingested in a
        # subsequent sync run.
        db_session.add(_event(source_event_id="e2", person_id=person.id, cost_usd=3.0))
        await db_session.commit()
        await recompute_all_rollups(db_session, sprint_numbers=[12])

        rollup = (
            await db_session.execute(select(SprintPersonRollup).where(SprintPersonRollup.person_id == person.id))
        ).scalar_one()
        assert float(rollup.total_cost_usd) == pytest.approx(4.0)
        assert rollup.event_count == 2


class TestUnmappedIdentityBucket:
    async def test_unmapped_event_counts_in_sprint_rollup_but_not_person_rollup(self, db_session):
        await _seed_reference_data(db_session)
        db_session.add(_event(source_event_id="e1", person_id=None, raw_identity="ghost@contractor.io", cost_usd=5.0))
        await db_session.commit()

        await recompute_all_rollups(db_session, sprint_numbers=[12])

        sprint_rows = (
            await db_session.execute(select(SprintRollup).where(SprintRollup.sprint_number == 12))
        ).scalars().all()
        assert any(r.squad == UNMAPPED_SQUAD and float(r.total_cost_usd) == pytest.approx(5.0) for r in sprint_rows)

        # Structurally excluded (WHERE person_id IS NOT NULL in the rollup
        # query itself), not merely filtered out downstream.
        person_rows = (await db_session.execute(select(SprintPersonRollup))).scalars().all()
        assert person_rows == []
