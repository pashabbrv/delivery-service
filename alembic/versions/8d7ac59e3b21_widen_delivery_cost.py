"""Widen delivery cost precision to support valid large parcels.

Revision ID: 8d7ac59e3b21
Revises: 4b28951d5a00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8d7ac59e3b21"
down_revision: str | Sequence[str] | None = "4b28951d5a00"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "parcels",
        "delivery_cost_rub",
        existing_type=sa.Numeric(12, 2),
        type_=sa.Numeric(20, 2),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "parcels",
        "delivery_cost_rub",
        existing_type=sa.Numeric(20, 2),
        type_=sa.Numeric(12, 2),
        existing_nullable=True,
    )
