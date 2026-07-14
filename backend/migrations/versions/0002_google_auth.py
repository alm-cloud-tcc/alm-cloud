"""google (OIDC) sign-in support

Adds columns to support Google sign-in alongside email/password:
- users.hashed_password becomes nullable (Google accounts have no local password)
- users.auth_provider ('local' | 'google')
- users.picture (avatar URL from Google)

Revision ID: 0002_google_auth
Revises: 0001_initial
Create Date: 2026-07-07 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_google_auth"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("auth_provider", sa.String(length=32), nullable=False, server_default="local"),
    )
    op.add_column("users", sa.Column("picture", sa.String(length=512), nullable=True))
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "hashed_password",
            existing_type=sa.String(length=255),
            nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "hashed_password",
            existing_type=sa.String(length=255),
            nullable=False,
        )
    op.drop_column("users", "picture")
    op.drop_column("users", "auth_provider")
