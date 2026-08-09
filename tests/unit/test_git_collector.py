"""Tests for Git state capture."""
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from researchtrace.capture.git_collector import collect_git_info, _redact_url, GitInfo


class TestRedactUrl:
    def test_https_with_token(self):
        url = "https://token123@github.com/user/repo.git"
        result = _redact_url(url)
        assert "token123" not in result
        assert "[REDACTED]" in result

    def test_clean_https(self):
        url = "https://github.com/user/repo.git"
        result = _redact_url(url)
        assert result == url

    def test_ssh_url(self):
        url = "ssh://user@github.com/user/repo.git"
        result = _redact_url(url)
        assert "user@" not in result or "[REDACTED]" in result

    def test_http_with_password(self):
        url = "http://admin:secret@gitlab.com/repo.git"
        result = _redact_url(url)
        assert "secret" not in result
        assert "[REDACTED]" in result

    def test_git_at_url_preserved(self):
        url = "git@github.com:user/repo.git"
        result = _redact_url(url)
        # git@ style URLs are kept as-is (no credentials to redact)
        assert "github.com" in result
        assert "user/repo.git" in result


class TestGitInfo:
    def test_default_fields(self):
        info = GitInfo()
        assert info.branch is None
        assert info.commit_sha is None
        assert info.commit_subject is None
        assert info.repository_dirty is None
        assert info.tracked_diff is None
        assert info.untracked_files == []
        assert info.remote_url_redacted is None
        assert info.warnings == []


class TestCollectGitInfo:
    def test_non_git_directory(self, tmp_path):
        info = collect_git_info(tmp_path)
        # Should have warnings, not crash
        assert isinstance(info.warnings, list)
        assert len(info.warnings) > 0

    @patch("researchtrace.capture.git_collector._run_git")
    def test_git_not_available(self, mock_run_git):
        # Simulate git not installed
        mock_run_git.return_value = ("", False)
        info = collect_git_info(Path("/some/path"))
        assert any("not installed" in w.lower() or "not available" in w.lower()
                    for w in info.warnings)

    @patch("researchtrace.capture.git_collector._run_git")
    def test_not_a_repo(self, mock_run_git):
        # git --version succeeds but rev-parse fails
        def side_effect(args, cwd):
            if args == ["--version"]:
                return ("git version 2.40.0", True)
            return ("", False)
        mock_run_git.side_effect = side_effect
        info = collect_git_info(Path("/some/path"))
        assert any("not a git" in w.lower() for w in info.warnings)

    @patch("researchtrace.capture.git_collector._run_git")
    def test_full_info_collection(self, mock_run_git):
        def side_effect(args, cwd):
            if args == ["--version"]:
                return ("git version 2.40.0", True)
            if args == ["rev-parse", "--is-inside-work-tree"]:
                return ("true", True)
            if args == ["rev-parse", "--abbrev-ref", "HEAD"]:
                return ("main", True)
            if args == ["rev-parse", "HEAD"]:
                return ("abc123def456", True)
            if args == ["log", "-1", "--format=%s"]:
                return ("feat: add tests", True)
            if args == ["status", "--porcelain"]:
                return (" M src/file.py", True)
            if args == ["diff", "HEAD"]:
                return ("diff --git a/src/file.py", True)
            if args == ["ls-files", "--others", "--exclude-standard"]:
                return ("untracked.txt", True)
            if args == ["remote", "get-url", "origin"]:
                return ("https://github.com/user/repo.git", True)
            return ("", False)
        mock_run_git.side_effect = side_effect

        info = collect_git_info(Path("/some/path"))
        assert info.branch == "main"
        assert info.commit_sha == "abc123def456"
        assert info.commit_subject == "feat: add tests"
        assert info.repository_dirty is True
        assert info.tracked_diff == "diff --git a/src/file.py"
        assert "untracked.txt" in info.untracked_files
        assert info.remote_url_redacted == "https://github.com/user/repo.git"
        assert len(info.warnings) == 0

    @patch("researchtrace.capture.git_collector._run_git")
    def test_clean_repo(self, mock_run_git):
        def side_effect(args, cwd):
            if args == ["--version"]:
                return ("git version 2.40.0", True)
            if args == ["rev-parse", "--is-inside-work-tree"]:
                return ("true", True)
            if args == ["rev-parse", "--abbrev-ref", "HEAD"]:
                return ("main", True)
            if args == ["rev-parse", "HEAD"]:
                return ("abc123", True)
            if args == ["log", "-1", "--format=%s"]:
                return ("initial commit", True)
            if args == ["status", "--porcelain"]:
                return ("", True)  # clean
            if args == ["diff", "HEAD"]:
                return ("", True)  # no diff
            if args == ["ls-files", "--others", "--exclude-standard"]:
                return ("", True)  # no untracked
            if args == ["remote", "get-url", "origin"]:
                return ("", False)  # no remote
            return ("", False)
        mock_run_git.side_effect = side_effect

        info = collect_git_info(Path("/some/path"))
        assert info.repository_dirty is False
        assert info.tracked_diff is None
        assert info.untracked_files == []
        assert info.remote_url_redacted is None

    @patch("researchtrace.capture.git_collector._run_git")
    def test_redacted_remote_url(self, mock_run_git):
        def side_effect(args, cwd):
            if args == ["--version"]:
                return ("git version 2.40.0", True)
            if args == ["rev-parse", "--is-inside-work-tree"]:
                return ("true", True)
            if args == ["remote", "get-url", "origin"]:
                return ("https://ghp_secret@github.com/user/repo.git", True)
            return ("", False)
        mock_run_git.side_effect = side_effect

        info = collect_git_info(Path("/some/path"))
        assert info.remote_url_redacted is not None
        assert "ghp_secret" not in info.remote_url_redacted
        assert "[REDACTED]" in info.remote_url_redacted
