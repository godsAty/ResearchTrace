"""Add missing fields to failure_memory table.

Revision ID: 003
Revises: 002
Create Date: 2024-01-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite batch mode keeps the migration portable and rebuilds the table
    # safely when ALTER TABLE support differs between SQLite versions.
    with op.batch_alter_table("failure_memory") as batch_op:
        batch_op.add_column(sa.Column("title", sa.String(255), nullable=True))
        batch_op.add_column(sa.Column("symptom", sa.Text, nullable=True))
        batch_op.add_column(sa.Column("attempt", sa.Text, nullable=True))
        batch_op.add_column(
            sa.Column(
                "status",
                sa.String(20),
                nullable=False,
                server_default=sa.text("'active'"),
            )
        )
        batch_op.add_column(sa.Column("updated_at", sa.DateTime, nullable=True))
        batch_op.alter_column(
            "created_at",
            existing_type=sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
        )

    # Preserve the legacy attempted_fix value under the ORM's canonical field.
    op.execute(sa.text("UPDATE failure_memory SET attempt = attempted_fix"))
    with op.batch_alter_table("failure_memory") as batch_op:
        batch_op.drop_column("attempted_fix")


def downgrade() -> None:
    with op.batch_alter_table("failure_memory") as batch_op:
        batch_op.add_column(sa.Column("attempted_fix", sa.Text, nullable=True))

    op.execute(sa.text("UPDATE failure_memory SET attempted_fix = attempt"))
    with op.batch_alter_table("failure_memory") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("status")
        batch_op.drop_column("attempt")
        batch_op.drop_column("symptom")
        batch_op.drop_column("title")
