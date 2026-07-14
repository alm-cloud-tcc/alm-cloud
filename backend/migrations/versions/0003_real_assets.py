"""real market assets (Tesouro + B3) on instruments

Adds the source market and ticker of the real security to each instrument so
portfolios can be built from fetched Tesouro Direto / B3 securities.

Revision ID: 0003_real_assets
Revises: 0002_google_auth
Create Date: 2026-07-07 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_real_assets"
down_revision: Union[str, None] = "0002_google_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "instruments",
        sa.Column("market", sa.String(length=16), nullable=False, server_default="tesouro"),
    )
    op.add_column("instruments", sa.Column("ticker", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("instruments", "ticker")
    op.drop_column("instruments", "market")
