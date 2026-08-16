from datetime import datetime

from sqlalchemy import ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UsageEvent(Base):
    __tablename__ = "usage_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # Idempotency key — the vendor's own id/event_id/uid (or a content hash
    # for unrecognized-shape rows). Deduped on before validation.
    source_event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    source_shape: Mapped[str] = mapped_column(String(16), nullable=False)  # anthropic|openai|google|inhouse

    occurred_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, index=True)
    sprint_number: Mapped[int] = mapped_column(ForeignKey("sprints.sprint_number"), nullable=False, index=True)

    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), nullable=True, index=True)
    raw_identity: Mapped[str | None] = mapped_column(String(255), nullable=True)

    model_key: Mapped[str] = mapped_column(ForeignKey("models.model_key"), nullable=False, index=True)

    billable_input: Mapped[int] = mapped_column(Integer, nullable=False)
    cached_input: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False)

    cost_usd: Mapped[float] = mapped_column(Numeric(14, 6), nullable=False)

    activity: Mapped[str] = mapped_column(String(64), nullable=False)
    product: Mapped[str] = mapped_column(String(128), nullable=False)  # "Unattributed" when unmapped

    offered: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted: Mapped[int] = mapped_column(Integer, nullable=False)

    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    raw_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
