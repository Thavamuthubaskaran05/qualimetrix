from sqlalchemy import ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Sentinel used in place of NULL for `squad` on unmapped-identity rollup
# rows. Postgres UNIQUE constraints treat NULL as distinct-from-itself, so
# a real NULL would silently defeat ON CONFLICT idempotency on
# re-aggregation. A concrete sentinel string keeps upserts well-defined and
# still reads clearly as "not attributable to a squad" — see DECISIONS.md.
UNMAPPED_SQUAD = "__unmapped__"


class SprintRollup(Base):
    """Grain: (sprint_number, squad, product, model_key, activity).

    Squad-less (unmapped-identity) spend lives here under squad=UNMAPPED_SQUAD
    so it still counts toward org totals but is naturally excluded by any
    `WHERE squad = :real_squad` filter — see §2.6 "identity mapping"."""

    __tablename__ = "sprint_rollups"
    __table_args__ = (
        UniqueConstraint("sprint_number", "squad", "product", "model_key", "activity", name="uq_sprint_rollup_grain"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    sprint_number: Mapped[int] = mapped_column(ForeignKey("sprints.sprint_number"), nullable=False, index=True)
    squad: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    product: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    model_key: Mapped[str] = mapped_column(ForeignKey("models.model_key"), nullable=False, index=True)
    vendor: Mapped[str] = mapped_column(String(64), nullable=False)
    activity: Mapped[str] = mapped_column(String(64), nullable=False)

    total_cost_usd: Mapped[float] = mapped_column(Numeric(14, 6), nullable=False, default=0)
    total_billable_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cached_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_offered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_accepted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class SprintPersonRollup(Base):
    """Grain: (sprint_number, person_id, model_key, product). Mapped identities
    only — unmapped events never appear here, by construction (not by
    filter), so they structurally cannot leak into a per-person breakdown."""

    __tablename__ = "sprint_person_rollups"
    __table_args__ = (
        UniqueConstraint("sprint_number", "person_id", "model_key", "product", name="uq_sprint_person_rollup_grain"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    sprint_number: Mapped[int] = mapped_column(ForeignKey("sprints.sprint_number"), nullable=False, index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id"), nullable=False, index=True)
    model_key: Mapped[str] = mapped_column(ForeignKey("models.model_key"), nullable=False, index=True)
    product: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    total_cost_usd: Mapped[float] = mapped_column(Numeric(14, 6), nullable=False, default=0)
    total_billable_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cached_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_offered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_accepted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
