"""Initial schema — all tables.

Revision ID: 001
Revises:
Create Date: 2024-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Projects
    op.create_table(
        "projects",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("root_path", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.utcnow()),
        sa.Column("schema_version", sa.Integer, default=1),
    )

    # Git snapshots
    op.create_table(
        "git_snapshots",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("branch", sa.String(255), nullable=True),
        sa.Column("commit_sha", sa.String(40), nullable=True),
        sa.Column("commit_subject", sa.Text, nullable=True),
        sa.Column("repository_dirty", sa.Boolean, nullable=True),
        sa.Column("tracked_diff_artifact_id", sa.CHAR(32), nullable=True),
        sa.Column("untracked_file_manifest", sa.Text, nullable=True),
        sa.Column("remote_url_redacted", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Environment snapshots
    op.create_table(
        "environment_snapshots",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("python_version", sa.String(50), nullable=True),
        sa.Column("python_executable", sa.Text, nullable=True),
        sa.Column("platform", sa.String(100), nullable=True),
        sa.Column("architecture", sa.String(50), nullable=True),
        sa.Column("hostname_hash", sa.String(64), nullable=True),
        sa.Column("installed_packages", sa.Text, nullable=True),
        sa.Column("safe_environment_metadata", sa.Text, nullable=True),
        sa.Column("hardware", sa.Text, nullable=True),
        sa.Column("gpu", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Artifacts
    op.create_table(
        "artifacts",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("checksum", sa.String(64), nullable=True, index=True),
        sa.Column("original_relative_path", sa.Text, nullable=False),
        sa.Column("object_store_path", sa.Text, nullable=True),
        sa.Column("size_bytes", sa.Integer, default=0),
        sa.Column("mime_type", sa.String(100), nullable=True),
        sa.Column("artifact_kind", sa.String(20), default="other"),
        sa.Column("storage_mode", sa.String(20), default="metadata_only"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
        sa.Column("metadata_json", sa.Text, nullable=True),
        # Privacy fields
        sa.Column("classification", sa.String(30), nullable=True),
        sa.Column("content_risk", sa.String(20), nullable=True),
        sa.Column("scan_status", sa.String(20), nullable=True),
        sa.Column("policy_decision", sa.String(20), nullable=True),
        sa.Column("decision_reason", sa.Text, nullable=True),
        sa.Column("scanner_version", sa.String(20), nullable=True),
        sa.Column("scanned_bytes", sa.Integer, nullable=True),
        sa.Column("override_used", sa.Boolean, default=False),
        sa.Column("override_reason", sa.Text, nullable=True),
    )

    # Runs
    op.create_table(
        "runs",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column(
            "project_id", sa.CHAR(32), sa.ForeignKey("projects.id"), nullable=False, index=True
        ),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), default="created", index=True),
        sa.Column("command_json", sa.Text, nullable=True),
        sa.Column("display_command", sa.Text, nullable=True),
        sa.Column("cwd", sa.Text, nullable=True),
        sa.Column("started_at", sa.DateTime, nullable=True),
        sa.Column("finished_at", sa.DateTime, nullable=True),
        sa.Column("duration_ms", sa.Integer, nullable=True),
        sa.Column("exit_code", sa.Integer, nullable=True),
        sa.Column("parent_run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=True),
        sa.Column("replay_of_run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=True),
        sa.Column("git_snapshot_id", sa.CHAR(32), sa.ForeignKey("git_snapshots.id"), nullable=True),
        sa.Column(
            "environment_snapshot_id",
            sa.CHAR(32),
            sa.ForeignKey("environment_snapshots.id"),
            nullable=True,
        ),
        sa.Column("stdout_artifact_id", sa.CHAR(32), sa.ForeignKey("artifacts.id"), nullable=True),
        sa.Column("stderr_artifact_id", sa.CHAR(32), sa.ForeignKey("artifacts.id"), nullable=True),
        sa.Column("resource_summary", sa.Text, nullable=True),
        sa.Column("capture_warnings", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
        # Lifecycle fields
        sa.Column("phase", sa.String(20), nullable=True),
        sa.Column("owner_pid", sa.Integer, nullable=True),
        sa.Column("owner_started_at", sa.DateTime, nullable=True),
        sa.Column("heartbeat_at", sa.DateTime, nullable=True),
        sa.Column("timeout_seconds", sa.Float, nullable=True),
        sa.Column("termination_signal", sa.String(20), nullable=True),
    )

    # Legacy Metrics
    op.create_table(
        "metrics",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False, index=True),
        sa.Column("numeric_value", sa.Float, nullable=True),
        sa.Column("text_value", sa.Text, nullable=True),
        sa.Column("step", sa.Integer, nullable=True),
        sa.Column("epoch", sa.Integer, nullable=True),
        sa.Column("unit", sa.String(50), nullable=True),
        sa.Column("direction", sa.String(10), nullable=True),
        sa.Column("source_type", sa.String(30), default="manual"),
        sa.Column("source_reference", sa.Text, nullable=True),
        sa.Column("confidence", sa.Float, nullable=True),
        sa.Column("recorded_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Evidence Model v2
    op.create_table(
        "metric_series",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False, index=True),
        sa.Column("unit", sa.String(50), nullable=True),
        sa.Column("direction", sa.String(10), nullable=True),
        sa.Column("value_type", sa.String(20), default="numeric"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    op.create_table(
        "metric_points",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column(
            "series_id", sa.CHAR(32), sa.ForeignKey("metric_series.id"), nullable=False, index=True
        ),
        sa.Column("step", sa.Integer, nullable=True),
        sa.Column("epoch", sa.Integer, nullable=True),
        sa.Column("sequence", sa.Integer, nullable=True),
        sa.Column("numeric_value", sa.Float, nullable=True),
        sa.Column("text_value", sa.Text, nullable=True),
        sa.Column("recorded_at", sa.DateTime, server_default=sa.func.utcnow()),
        sa.Column("conflict_status", sa.String(20), default="none"),
    )

    op.create_table(
        "metric_evidence",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column(
            "point_id", sa.CHAR(32), sa.ForeignKey("metric_points.id"), nullable=False, index=True
        ),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("source_reference", sa.Text, nullable=True),
        sa.Column("confidence", sa.Float, nullable=True),
        sa.Column("extractor_name", sa.String(100), nullable=True),
        sa.Column("extractor_version", sa.String(20), nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Run artifacts
    op.create_table(
        "run_artifacts",
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), primary_key=True),
        sa.Column("artifact_id", sa.CHAR(32), sa.ForeignKey("artifacts.id"), primary_key=True),
        sa.Column("role", sa.String(50), nullable=True),
        sa.Column("change_type", sa.String(20), default="created"),
    )

    # File changes
    op.create_table(
        "file_changes",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=False, index=True),
        sa.Column("relative_path", sa.Text, nullable=False),
        sa.Column("change_type", sa.String(20), nullable=False),
        sa.Column("before_fingerprint", sa.Text, nullable=True),
        sa.Column("after_fingerprint", sa.Text, nullable=True),
    )

    # Notes
    op.create_table(
        "notes",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=True, index=True),
        sa.Column("kind", sa.String(20), default="general"),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Tags
    op.create_table(
        "tags",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Run tags
    op.create_table(
        "run_tags",
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), primary_key=True),
        sa.Column("tag_id", sa.CHAR(32), sa.ForeignKey("tags.id"), primary_key=True),
    )

    # Reports
    op.create_table(
        "reports",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("project_id", sa.CHAR(32), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("report_type", sa.String(50), nullable=False),
        sa.Column("start_date", sa.DateTime, nullable=True),
        sa.Column("end_date", sa.DateTime, nullable=True),
        sa.Column("format", sa.String(20), default="markdown"),
        sa.Column("content_checksum", sa.String(64), nullable=True),
        sa.Column("output_artifact_id", sa.CHAR(32), sa.ForeignKey("artifacts.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    # Research features
    op.create_table(
        "experiment_groups",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("group_type", sa.String(50), default="custom"),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    op.create_table(
        "experiment_group_members",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column(
            "group_id",
            sa.CHAR(32),
            sa.ForeignKey("experiment_groups.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=False, index=True),
        sa.Column("role", sa.String(50), nullable=True),
        sa.Column("added_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    op.create_table(
        "research_decisions",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("decision", sa.Text, nullable=False),
        sa.Column("rationale", sa.Text, nullable=True),
        sa.Column("rejected_alternatives", sa.Text, nullable=True),
        sa.Column("review_condition", sa.Text, nullable=True),
        sa.Column("status", sa.String(20), default="active"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.utcnow()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.utcnow()),
    )

    op.create_table(
        "decision_evidence",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column(
            "decision_id",
            sa.CHAR(32),
            sa.ForeignKey("research_decisions.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=False, index=True),
        sa.Column("evidence_type", sa.String(50), default="supporting"),
        sa.Column("notes", sa.Text, nullable=True),
    )

    op.create_table(
        "failure_memory",
        sa.Column("id", sa.CHAR(32), primary_key=True),
        sa.Column("run_id", sa.CHAR(32), sa.ForeignKey("runs.id"), nullable=True, index=True),
        sa.Column("failure_category", sa.String(100), nullable=False),
        sa.Column("root_cause", sa.Text, nullable=True),
        sa.Column("attempted_fix", sa.Text, nullable=True),
        sa.Column("result", sa.Text, nullable=True),
        sa.Column("retry_condition", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.text("CURRENT_TIMESTAMP")),
    )


def downgrade() -> None:
    op.drop_table("failure_memory")
    op.drop_table("decision_evidence")
    op.drop_table("research_decisions")
    op.drop_table("experiment_group_members")
    op.drop_table("experiment_groups")
    op.drop_table("reports")
    op.drop_table("run_tags")
    op.drop_table("tags")
    op.drop_table("notes")
    op.drop_table("file_changes")
    op.drop_table("run_artifacts")
    op.drop_table("metric_evidence")
    op.drop_table("metric_points")
    op.drop_table("metric_series")
    op.drop_table("metrics")
    op.drop_table("runs")
    op.drop_table("artifacts")
    op.drop_table("environment_snapshots")
    op.drop_table("git_snapshots")
    op.drop_table("projects")
