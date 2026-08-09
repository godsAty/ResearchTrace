"""Project initialization and management service."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console

from researchtrace.config.settings import (
    ProjectConfig,
    find_git_root,
    load_config,
)
from researchtrace.storage.database import init_database
from researchtrace.storage.repositories import ProjectRepository

console = Console()


class ProjectService:
    """Handles project initialization and discovery."""

    def __init__(self, project_root: Path | None = None) -> None:
        self.project_root = project_root

    def init_project(
        self,
        root: Path | None = None,
        name: str | None = None,
    ) -> Path:
        """Initialize a ResearchTrace project.

        Returns the project root path.
        """
        target = root or Path.cwd()
        target = target.resolve()

        # Detect git root or use cwd
        git_root = find_git_root(target)
        project_root = git_root if git_root else target

        # Validate an existing database before creating directories, changing
        # config, running migrations, or touching the Project row.
        rt_dir = project_root / ".researchtrace"
        config_path = project_root / ".researchtrace.toml"
        db_path = rt_dir / "researchtrace.db"
        if db_path.exists():
            from researchtrace.exceptions import SchemaIncompatibleError
            from researchtrace.storage.database import (
                SUPPORTED_SCHEMA_REVISIONS,
                get_database_revision,
                validate_schema_for_revision,
            )

            revision = get_database_revision(db_path)
            if revision not in SUPPORTED_SCHEMA_REVISIONS:
                raise SchemaIncompatibleError(
                    [
                        "Alembic revision mismatch: "
                        f"expected one of {', '.join(sorted(SUPPORTED_SCHEMA_REVISIONS))}; "
                        f"got {revision or 'missing'}"
                    ]
                )
            valid, issues = validate_schema_for_revision(db_path, revision)
            if not valid:
                raise SchemaIncompatibleError(issues)

        # Create directories only after the read-only validation gate.

        rt_dir.mkdir(exist_ok=True)
        (rt_dir / "objects").mkdir(exist_ok=True)
        (rt_dir / "runs").mkdir(exist_ok=True)
        (rt_dir / "reports").mkdir(exist_ok=True)
        (rt_dir / "logs").mkdir(exist_ok=True)

        # Create or preserve config
        if not config_path.exists():
            config = ProjectConfig(name=name or project_root.name)
            self._write_config(config_path, config)
        else:
            # Load existing config to get the name
            config = load_config(project_root)

        # Migrate only a fresh database or a validated known revision.
        init_database(db_path)

        from researchtrace.storage.database import ProjectDatabase, get_session

        with ProjectDatabase(db_path) as db, get_session(db.session_factory) as session:
            proj_repo = ProjectRepository(session)
            project = proj_repo.get_or_create(name or config.name, str(project_root))

            # Reconcile: update root_path if stale
            if project.root_path != str(project_root):
                project.root_path = str(project_root)
                session.flush()

            # Reconcile: update name from config (config is authoritative)
            # If explicit --name provided, update both DB and config file
            if name:
                project.name = name
                config.name = name
                session.flush()
                # Atomically update config file to match
                self._write_config(config_path, config)
            elif project.name != config.name:
                # Config is authoritative — sync DB to match config
                project.name = config.name
                session.flush()

        # Update .gitignore
        self._update_gitignore(project_root)

        console.print(f"[green]OK[/green] ResearchTrace project initialized at: {project_root}")
        console.print(f"  Config: {config_path.relative_to(project_root)}")
        console.print(f"  Database: {(rt_dir / 'researchtrace.db').relative_to(project_root)}")
        console.print(f"  Object store: {(rt_dir / 'objects').relative_to(project_root)}")

        return project_root

    def _find_git_root(self, path: Path) -> Path | None:
        """Find the Git repository root."""
        import subprocess

        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=str(path),
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return Path(result.stdout.strip()).resolve()
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            pass
        return None

    def _write_config(self, path: Path, config: ProjectConfig) -> None:
        """Write configuration to TOML file."""
        lines = [
            f'name = "{config.name}"',
            "",
            "[capture]",
            f"follow_symlinks = {str(config.capture.follow_symlinks).lower()}",
            f"resource_monitor = {str(config.capture.resource_monitor).lower()}",
            f"redact_logs = {str(config.capture.redact_logs).lower()}",
            f"artifact_max_bytes = {config.capture.artifact_max_bytes}",
            f"hash_max_bytes = {config.capture.hash_max_bytes}",
            "",
            "[capture.ignore]",
            "patterns = [",
        ]
        for pattern in config.capture.ignore.patterns:
            lines.append(f'  "{pattern}",')
        lines += [
            "]",
            "",
            "[metrics]",
            f"generic_log_extraction = {str(config.metrics.generic_log_extraction).lower()}",
            f"json_inspection_max_bytes = {config.metrics.json_inspection_max_bytes}",
            f"csv_inspection_max_bytes = {config.metrics.csv_inspection_max_bytes}",
            "",
            "[web]",
            f'host = "{config.web.host}"',
            f"port = {config.web.port}",
            f'language = "{config.web.language}"',
            "",
            "[privacy]",
            f"record_environment_values = {str(config.privacy.record_environment_values).lower()}",
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _update_gitignore(self, project_root: Path) -> None:
        """Add .researchtrace/ to .gitignore without damaging existing content."""
        gitignore = project_root / ".gitignore"
        entry = ".researchtrace/"

        if gitignore.exists():
            content = gitignore.read_text(encoding="utf-8")
            if entry in content:
                return
            # Add entry with proper spacing
            if content and not content.endswith("\n"):
                content += "\n"
            content += f"\n# ResearchTrace runtime data\n{entry}\n"
            gitignore.write_text(content, encoding="utf-8")
        else:
            gitignore.write_text(f"# ResearchTrace runtime data\n{entry}\n", encoding="utf-8")
