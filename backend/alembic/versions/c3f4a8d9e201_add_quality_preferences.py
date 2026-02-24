"""add quality preferences

Revision ID: c3f4a8d9e201
Revises: b7c1d2a44f9e
Create Date: 2026-02-21 02:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3f4a8d9e201"
down_revision: Union[str, Sequence[str], None] = "b7c1d2a44f9e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "quality_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scope_type", sa.String(length=30), nullable=False),
        sa.Column("scope_id", sa.String(length=120), nullable=False),
        sa.Column("preferred_profile_id", sa.String(length=100), nullable=True),
        sa.Column("rule_overrides", sa.JSON(), nullable=True),
        sa.Column("style", sa.String(length=20), nullable=True),
        sa.Column("explanation_level", sa.String(length=20), nullable=True),
        sa.Column("mode", sa.String(length=30), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.TIMESTAMP(), server_default=sa.text("now()"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scope_type", "scope_id", name="uq_quality_pref_scope"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("quality_preferences", schema="public")
