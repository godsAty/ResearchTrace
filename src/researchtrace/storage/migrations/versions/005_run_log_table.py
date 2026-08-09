"""Add RunLog table for formal log lifecycle tracking.

Revision ID: 005
Revises: 004
Create Date: 2024-01-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "run_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("runs.id"), nullable=False, index=True),
        sa.Column("stream", sa.String(10), nullable=False),
        sa.Column("state", sa.String(20), server_default="writing"),
        sa.Column("active_temp_path", sa.Text, nullable=True),
        sa.Column("object_checksum", sa.String(64), nullable=True),
        sa.Column("object_store_path", sa.Text, nullable=True),
        sa.Column("artifact_id", sa.String(36), sa.ForeignKey("artifacts.id"), nullable=True),
        sa.Column("size_bytes", sa.Integer, server_default="0"),
        sa.Column("line_count", sa.Integer, server_default="0"),
        sa.Column("encoding", sa.String(20), server_default="utf-8"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("finalized_at", sa.DateTime(), nullable=True),
        sa.Column("finalized", sa.Boolean, server_default="0"),
        sa.Column("truncated", sa.Boolean, server_default="0"),
        sa.Column("recovery_status", sa.String(50), nullable=True),
        sa.Column("warning", sa.Text, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("run_logs")
