"""initial ALM schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "portfolios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_portfolios"),
    )

    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("portfolio_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("instrument_type", sa.String(length=32), nullable=True),
        sa.Column("asset_class", sa.String(length=64), nullable=True),
        sa.Column("face_value", sa.Numeric(18, 6), nullable=False),
        sa.Column("coupon_rate", sa.Numeric(12, 8), nullable=True),
        sa.Column("maturity_years", sa.Float(), nullable=False),
        sa.Column("frequency", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=True),
        sa.ForeignKeyConstraint(
            ["portfolio_id"],
            ["portfolios.id"],
            name="fk_instruments_portfolio_id_portfolios",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_instruments"),
    )
    op.create_index(
        "ix_instruments_portfolio_id", "instruments", ["portfolio_id"], unique=False
    )

    op.create_table(
        "liability_cohorts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("annual_payment", sa.Numeric(18, 6), nullable=False),
        sa.Column("start_year", sa.Float(), nullable=False),
        sa.Column("end_year", sa.Float(), nullable=False),
        sa.Column("growth_rate", sa.Numeric(12, 8), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_liability_cohorts"),
    )

    op.create_table(
        "assumption_sets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("curve", sa.JSON(), nullable=False),
        sa.Column("selic_rate", sa.Numeric(12, 8), nullable=True),
        sa.Column("inflation_rate", sa.Numeric(12, 8), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_assumption_sets"),
        sa.UniqueConstraint("name", "version", name="uq_assumption_name_version"),
    )

    op.create_table(
        "calculation_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("portfolio_id", sa.Integer(), nullable=True),
        sa.Column("liability_cohort_id", sa.Integer(), nullable=True),
        sa.Column("assumption_set_id", sa.Integer(), nullable=True),
        sa.Column("assumption_version", sa.Integer(), nullable=True),
        sa.Column("inputs", sa.JSON(), nullable=True),
        sa.Column("results", sa.JSON(), nullable=True),
        sa.Column("created_by", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["portfolio_id"], ["portfolios.id"],
            name="fk_calculation_runs_portfolio_id_portfolios",
        ),
        sa.ForeignKeyConstraint(
            ["liability_cohort_id"], ["liability_cohorts.id"],
            name="fk_calculation_runs_liability_cohort_id_liability_cohorts",
        ),
        sa.ForeignKeyConstraint(
            ["assumption_set_id"], ["assumption_sets.id"],
            name="fk_calculation_runs_assumption_set_id_assumption_sets",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_calculation_runs"),
    )


def downgrade() -> None:
    op.drop_table("calculation_runs")
    op.drop_table("assumption_sets")
    op.drop_table("liability_cohorts")
    op.drop_index("ix_instruments_portfolio_id", table_name="instruments")
    op.drop_table("instruments")
    op.drop_table("portfolios")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
