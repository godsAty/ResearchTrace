"""Add Privacy format detection and separated policy decisions.

Revision ID: 004
Revises: 003
Create Date: 2024-01-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add format detection fields
    with op.batch_alter_table("artifacts") as batch_op:
        batch_op.add_column(sa.Column("format_status", sa.String(30), nullable=True))
        batch_op.add_column(sa.Column("detected_format", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("format_detector_version", sa.String(20), nullable=True))

    # Add separated policy decisions
    with op.batch_alter_table("artifacts") as batch_op:
        batch_op.add_column(sa.Column("storage_decision", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("export_decision", sa.String(20), nullable=True))

    # Add scan timestamp
    with op.batch_alter_table("artifacts") as batch_op:
        batch_op.add_column(sa.Column("scanned_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    # Remove new fields
    with op.batch_alter_table("artifacts") as batch_op:
        batch_op.drop_column("scanned_at")
        batch_op.drop_column("export_decision")
        batch_op.drop_column("storage_decision")
        batch_op.drop_column("format_detector_version")
        batch_op.drop_column("detected_format")
        batch_op.drop_column("format_status")
