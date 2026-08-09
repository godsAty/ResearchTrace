"""Integration tests for notes and tags."""
import sys
from pathlib import Path

import pytest

from researchtrace.services.project_service import ProjectService
from researchtrace.storage.database import ProjectDatabase, get_session
from researchtrace.storage.repositories import NoteRepository, TagRepository, RunRepository


class TestNotesAndTags:
    """Test notes and tags on runs."""

    @pytest.fixture
    def project_with_run(self, tmp_path):
        """Create a project with one run."""
        svc = ProjectService()
        project = svc.init_project(root=tmp_path, name="test")

        script = project / "test.py"
        script.write_text("print('ok')\n")

        from researchtrace.services.run_service import RunService
        run_svc = RunService(project)
        run_id = run_svc.execute_run(command=[sys.executable, str(script)])
        return project, run_id

    def test_add_note(self, project_with_run):
        project, run_id = project_with_run
        db_path = project / ".researchtrace" / "researchtrace.db"

        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                note_repo = NoteRepository(session)
                note = note_repo.add(run_id=run_id, body="The model overfit.", kind="observation")
                assert note.id is not None
                assert note.body == "The model overfit."
                assert note.kind == "observation"

    def test_add_tag(self, project_with_run):
        project, run_id = project_with_run
        db_path = project / ".researchtrace" / "researchtrace.db"

        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                tag_repo = TagRepository(session)
                tag_repo.add_to_run(run, "baseline")

                tags = tag_repo.get_for_run(run)
                assert any(t.name == "baseline" for t in tags)

    def test_remove_tag(self, project_with_run):
        project, run_id = project_with_run
        db_path = project / ".researchtrace" / "researchtrace.db"

        with ProjectDatabase(db_path) as db:
            with get_session(db.session_factory) as session:
                run_repo = RunRepository(session)
                run = run_repo.get(run_id)
                tag_repo = TagRepository(session)
                tag_repo.add_to_run(run, "ablation")
                removed = tag_repo.remove_from_run(run, "ablation")
                assert removed is True

                tags = tag_repo.get_for_run(run)
                assert not any(t.name == "ablation" for t in tags)
