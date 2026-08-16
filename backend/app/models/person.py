from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Person(Base):
    __tablename__ = "people"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    employee_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)  # job title: Developer / QA Engineer / Tech Lead
    squad: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    primary_product: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # RBAC role for the dashboard: member / squad_lead / manager / leadership.
    # Distinct from `role` (job title) — see DECISIONS.md.
    dashboard_role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
