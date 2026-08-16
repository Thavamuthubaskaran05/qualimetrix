"""fix frozen now() server defaults

Revision ID: 2eba778f031a
Revises: 9195e3836287
Create Date: 2026-08-16 19:43:10.864490

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '2eba778f031a'
down_revision: Union[str, None] = '9195e3836287'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The original migration passed server_default="now()" as a plain Python
    # string to SQLAlchemy, which rendered it as a quoted literal in DDL
    # (DEFAULT 'now()') instead of a function call (DEFAULT now()). Postgres
    # parsed that literal once, at the moment this column was created, and
    # froze it into a fixed timestamp constant in the catalog — every row
    # since has silently gotten that same frozen "now" instead of a fresh
    # one per insert. sa.text("now()") renders as a genuine function-call
    # default, re-evaluated on every row.
    op.alter_column("sync_runs", "started_at", server_default=sa.text("now()"))
    op.alter_column("usage_events", "ingested_at", server_default=sa.text("now()"))
    op.alter_column("quarantine", "quarantined_at", server_default=sa.text("now()"))


def downgrade() -> None:
    op.alter_column("sync_runs", "started_at", server_default=sa.text("'now()'"))
    op.alter_column("usage_events", "ingested_at", server_default=sa.text("'now()'"))
    op.alter_column("quarantine", "quarantined_at", server_default=sa.text("'now()'"))
