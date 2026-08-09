"""Add unique constraints for research tables.

Revision ID: 002
Revises: 001
Create Date: 2024-01-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Deduplicate existing group members before adding constraint
    # Keep the earliest entry for each (group_id, run_id) pair
    op.execute("""
        DELETE FROM experiment_group_members
        WHERE rowid NOT IN (
            SELECT MIN(rowid)
            FROM experiment_group_members
            GROUP BY group_id, run_id
        )
    """)

    # Deduplicate existing decision evidence
    op.execute("""
        DELETE FROM decision_evidence
        WHERE rowid NOT IN (
            SELECT MIN(rowid)
            FROM decision_evidence
            GROUP BY decision_id, run_id, evidence_type
        )
    """)

    # Add unique constraints
    # SQLite doesn't support ALTER TABLE ADD CONSTRAINT, so we use batch_alter_table
    with op.batch_alter_table("experiment_group_members") as batch_op:
        batch_op.create_unique_constraint("uq_group_run", ["group_id", "run_id"])

    with op.batch_alter_table("decision_evidence") as batch_op:
        batch_op.create_unique_constraint("uq_decision_run_evidence", ["decision_id", "run_id", "evidence_type"])


def downgrade() -> None:
    with op.batch_alter_table("decision_evidence") as batch_op:
        batch_op.drop_constraint("uq_decision_run_evidence", type_="unique")

    with op.batch_alter_table("experiment_group_members") as batch_op:
        batch_op.drop_constraint("uq_group_run", type_="unique")
