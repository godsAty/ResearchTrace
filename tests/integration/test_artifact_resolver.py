"""Contract tests for Artifact Resolver."""
import pytest
from pathlib import Path
from uuid import uuid4

from researchtrace.services.project_service import ProjectService
from researchtrace.services.run_service import RunService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import ArtifactRepository
from researchtrace.domain.models import generate_id


@pytest.fixture
def project_with_artifacts(tmp_path):
    """Create a project with artifacts."""
    svc = ProjectService()
    project = svc.init_project(root=tmp_path, name="resolver-test")
    db_path = project / ".researchtrace" / "researchtrace.db"

    # Create test file
    test_file = project / "test.py"
    test_file.write_text("print('test')\n")

    # Create run
    run_svc = RunService(project)
    run_id = run_svc.execute_run(command=["python", str(test_file)])

    return project, run_id


@pytest.fixture
def session(project_with_artifacts):
    """Get database session."""
    project, _ = project_with_artifacts
    db_path = project / ".researchtrace" / "researchtrace.db"
    db = ProjectDatabase(db_path)
    with get_session(db.session_factory) as session:
        yield session
    db.dispose()


class TestArtifactResolver:
    """Test Artifact ID resolution."""

    def test_canonical_uuid_resolves(self, session):
        """Canonical UUID should resolve directly."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id
        from researchtrace.domain.models import Artifact

        # Get an existing artifact
        artifacts = session.query(Artifact).all()
        if not artifacts:
            pytest.skip("No artifacts to test")
        art = artifacts[0]

        # Resolve by full UUID
        resolved = resolve_artifact_id(session, art.id)
        assert resolved.id == art.id

    def test_missing_id_raises_not_found(self, session):
        """Missing artifact ID should raise ArtifactNotFoundError."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id, ArtifactNotFoundError

        fake_id = str(uuid4())
        with pytest.raises(ArtifactNotFoundError):
            resolve_artifact_id(session, fake_id)

    def test_empty_id_raises_invalid(self, session):
        """Empty ID should raise InvalidArtifactIdError."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id, InvalidArtifactIdError

        with pytest.raises(InvalidArtifactIdError):
            resolve_artifact_id(session, "")

    def test_short_prefix_raises_invalid(self, session):
        """Prefix < 8 chars should raise InvalidArtifactIdError."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id, InvalidArtifactIdError

        with pytest.raises(InvalidArtifactIdError):
            resolve_artifact_id(session, "abc")

    def test_unique_prefix_resolves(self, session):
        """Unique 8-char prefix should resolve."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id
        from researchtrace.domain.models import Artifact

        # Get an existing artifact
        artifacts = session.query(Artifact).all()
        if not artifacts:
            pytest.skip("No artifacts to test")
        art = artifacts[0]

        # Resolve by prefix
        prefix = art.id[:8]
        resolved = resolve_artifact_id(session, prefix)
        assert resolved.id == art.id

    def test_hex32_resolves(self, session):
        """32-char hex (no hyphens) should resolve."""
        from researchtrace.services.artifact_resolver import resolve_artifact_id
        from researchtrace.domain.models import Artifact

        # Get an existing artifact
        artifacts = session.query(Artifact).all()
        if not artifacts:
            pytest.skip("No artifacts to test")
        art = artifacts[0]

        # Remove hyphens
        hex32 = art.id.replace("-", "")
        resolved = resolve_artifact_id(session, hex32)
        assert resolved.id == art.id
