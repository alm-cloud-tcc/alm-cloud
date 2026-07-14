"""liability headcount decomposition (participants + avg_benefit)

Stores the beneficiary headcount and average annual benefit behind a liability
cohort's annual payment (annual_payment = participants * avg_benefit), so the
calculator's inputs are persisted alongside the derived value.

Revision ID: 0004_liability_participants
Revises: 0003_real_assets
Create Date: 2026-07-07 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_liability_participants"
down_revision: Union[str, None] = "0003_real_assets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("liability_cohorts", sa.Column("participants", sa.Integer(), nullable=True))
    op.add_column("liability_cohorts", sa.Column("avg_benefit", sa.Numeric(18, 6), nullable=True))


def downgrade() -> None:
    op.drop_column("liability_cohorts", "avg_benefit")
    op.drop_column("liability_cohorts", "participants")
