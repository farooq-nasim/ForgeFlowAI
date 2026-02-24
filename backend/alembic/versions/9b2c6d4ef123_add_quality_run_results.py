"""add quality run results

Revision ID: 9b2c6d4ef123
Revises: edfe9403cc0b
Create Date: 2026-02-20 09:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9b2c6d4ef123"
down_revision: Union[str, Sequence[str], None] = "edfe9403cc0b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "quality_run_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=50), nullable=False),
        sa.Column("table_name", sa.String(length=200), nullable=False),
        sa.Column("source_namespace", sa.String(length=100), nullable=False),
        sa.Column("target_namespace", sa.String(length=100), nullable=False),
        sa.Column("rows_in", sa.Integer(), nullable=True),
        sa.Column("rows_out", sa.Integer(), nullable=True),
        sa.Column("duplicates_removed", sa.Integer(), nullable=True),
        sa.Column("null_violations", sa.JSON(), nullable=True),
        sa.Column("type_coercions", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(), server_default=sa.text("now()"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        schema="public",
    )


def downgrade() -> None:
    op.drop_table("quality_run_results", schema="public")
