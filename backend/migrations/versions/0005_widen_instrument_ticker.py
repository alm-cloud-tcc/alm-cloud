"""Widen instruments.ticker for long Tesouro labels.

Revision ID: 0005_widen_instrument_ticker
Revises: 0004_liability_participants
Create Date: 2026-07-12 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_widen_instrument_ticker"
down_revision: Union[str, None] = "0004_liability_participants"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "instruments",
        "ticker",
        existing_type=sa.String(length=32),
        type_=sa.String(length=128),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "instruments",
        "ticker",
        existing_type=sa.String(length=128),
        type_=sa.String(length=32),
        existing_nullable=True,
    )
