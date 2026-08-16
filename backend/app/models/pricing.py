from datetime import date

from sqlalchemy import Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Model(Base):
    """Canonical model identity. Raw vendor model strings (including dated/
    versioned variants) resolve down to one row here — see
    app/services/model_resolution.py for the alias table."""

    __tablename__ = "models"

    model_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    vendor: Mapped[str] = mapped_column(String(64), nullable=False)


class PricingRate(Base):
    """Time-versioned pricing. For a given model_key, the applicable rate for
    an event is the row with the greatest effective_from <= the event's date."""

    __tablename__ = "pricing"
    __table_args__ = (UniqueConstraint("model_key", "effective_from", name="uq_pricing_model_effective_from"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    model_key: Mapped[str] = mapped_column(ForeignKey("models.model_key"), nullable=False, index=True)
    input_usd_per_mtok: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False)
    output_usd_per_mtok: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False)
    cached_input_usd_per_mtok: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
