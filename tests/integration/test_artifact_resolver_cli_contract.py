"""CLI contract tests for Artifact Resolver integration.

Tests that all CLI commands accepting Artifact ID correctly use the unified Resolver.
"""
import pytest
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.domain.models import Artifact


@pytest.fixture
def project_with_artifacts(tmp_path):
    """Create a project with artifacts."""
    svc = ProjectService()
    project = svc.init_project(root=tmp_path, name="cli-test")

    # Create a test script and run it
    test_file = project / "test.py"
    test_file.write_text("print('test')\nimport sys\nprint('error', file=sys.stderr)\n")

    run_svc = RunService(project)
    run_id = run_svc.execute_run(command=[sys.executable, str(test_file)])

    return project, run_id


@pytest.fixture
def cli_runner(project_with_artifacts):
    """Create CLI runner with proper working directory."""
    from typer.testing import CliRunner
    from researchtrace.cli.app import app
    import os

    project, run_id = project_with_artifacts
    runner = CliRunner()

    # Change to project directory for CLI commands
    original_cwd = os.getcwd()
    os.chdir(str(project))
    yield runner, app, project_with_artifacts
    os.chdir(original_cwd)


class TestArtifactResolverCLIContract:
    """Test Artifact Resolver integration in CLI commands."""

    def test_privacy_explain_missing(self, cli_runner):
        """Missing artifact should fail with non-zero exit."""
        runner, app, _ = cli_runner

        import uuid
        fake_id = str(uuid.uuid4())
        result = runner.invoke(app, ["privacy", "explain", fake_id])
        assert result.exit_code != 0
        assert "not found" in result.output.lower() or "error" in result.output.lower()

    def test_privacy_explain_invalid_short_id(self, cli_runner):
        """Invalid artifact ID (too short) should fail with non-zero exit."""
        runner, app, _ = cli_runner

        result = runner.invoke(app, ["privacy", "explain", "abc"])
        assert result.exit_code != 0

    def test_privacy_explain_no_traceback_on_missing(self, cli_runner):
        """Error output should not contain Traceback."""
        runner, app, _ = cli_runner

        import uuid
        fake_id = str(uuid.uuid4())
        result = runner.invoke(app, ["privacy", "explain", fake_id])
        assert "Traceback" not in result.output

    def test_privacy_scan_artifact_missing(self, cli_runner):
        """Missing artifact should fail."""
        runner, app, _ = cli_runner

        import uuid
        fake_id = str(uuid.uuid4())
        result = runner.invoke(app, ["privacy", "scan", "--artifact", fake_id])
        assert result.exit_code != 0

    def test_privacy_scan_artifact_invalid(self, cli_runner):
        """Invalid artifact ID should fail."""
        runner, app, _ = cli_runner

        result = runner.invoke(app, ["privacy", "scan", "--artifact", "abc"])
        assert result.exit_code != 0

    def test_privacy_explain_invalid_format(self, cli_runner):
        """Invalid format artifact ID should fail."""
        runner, app, _ = cli_runner

        result = runner.invoke(app, ["privacy", "explain", "not-a-valid-id!!"])
        assert result.exit_code != 0

    def test_privacy_scan_run_still_works(self, cli_runner):
        """Run-based scan should still work."""
        runner, app, (project, run_id) = cli_runner

        result = runner.invoke(app, ["privacy", "scan", "--run", run_id[:8]])
        assert result.exit_code == 0


@pytest.fixture
def ambiguous_project(tmp_path):
    """Create a project with two artifacts sharing an 8-char prefix."""
    import uuid as uuid_mod

    svc = ProjectService()
    project = svc.init_project(root=tmp_path, name="ambig-test")

    db_path = project / ".researchtrace" / "researchtrace.db"
    prefix = "aaaaaaaa"
    art1_id = f"{prefix}-{str(uuid_mod.uuid4())[9:]}"
    art2_id = f"{prefix}-{str(uuid_mod.uuid4())[9:]}"

    with ProjectDatabase(db_path) as db:
        with get_session(db.session_factory) as session:
            art1 = Artifact(
                id=art1_id, original_relative_path="ambig1.txt",
                size_bytes=100, checksum="c" * 64,
                artifact_kind="text", storage_mode="copied",
                classification="text_scan", scan_status="scanned",
                content_risk="clean", storage_decision="copy_verbatim",
                export_decision="copy_verbatim", decision_reason="Clean",
            )
            art2 = Artifact(
                id=art2_id, original_relative_path="ambig2.txt",
                size_bytes=100, checksum="d" * 64,
                artifact_kind="text", storage_mode="copied",
                classification="text_scan", scan_status="scanned",
                content_risk="clean", storage_decision="copy_verbatim",
                export_decision="copy_verbatim", decision_reason="Clean",
            )
            session.add(art1)
            session.add(art2)
            session.commit()

    return project, prefix


@pytest.fixture
def ambig_cli_runner(ambiguous_project):
    """Create CLI runner for ambiguous project."""
    from typer.testing import CliRunner
    from researchtrace.cli.app import app
    import os

    project, prefix = ambiguous_project
    runner = CliRunner()

    original_cwd = os.getcwd()
    os.chdir(str(project))
    yield runner, app, project, prefix
    os.chdir(original_cwd)


class TestArtifactResolverAmbiguousCLI:
    """Test CLI behavior with ambiguous artifact prefixes."""

    def test_privacy_scan_cli_rejects_ambiguous_artifact_prefix(self, ambig_cli_runner):
        """Privacy scan CLI should reject ambiguous prefix with non-zero exit."""
        runner, app, project, prefix = ambig_cli_runner

        # Count scanned artifacts before
        db_path = project / ".researchtrace" / "researchtrace.db"
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                from researchtrace.domain.models import Artifact as Art
                before_scanned = session.query(Art).filter(Art.scan_status == "scanned").count()

        result = runner.invoke(app, ["privacy", "scan", "--artifact", prefix])

        # Must fail
        assert result.exit_code != 0

        # Must mention ambiguity
        output = result.output.lower()
        assert "ambiguous" in output or "multiple" in output or "matches" in output

        # Must not contain internal details
        assert "Traceback" not in result.output
        assert "sqlalchemy" not in result.output.lower()
        assert "sqlite" not in result.output.lower()

        # Must not have changed scan status
        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                after_scanned = session.query(Art).filter(Art.scan_status == "scanned").count()
        assert after_scanned == before_scanned

    def test_privacy_explain_cli_rejects_ambiguous_artifact_prefix(self, ambig_cli_runner):
        """Privacy explain CLI should reject ambiguous prefix with non-zero exit."""
        runner, app, project, prefix = ambig_cli_runner

        result = runner.invoke(app, ["privacy", "explain", prefix])

        # Must fail
        assert result.exit_code != 0

        # Must not contain Traceback or secret content
        assert "Traceback" not in result.output
        assert "sk-" not in result.output.lower()
        assert "api_key" not in result.output.lower()
