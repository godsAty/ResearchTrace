"""Tests for sensitive file handling."""
import pytest
from researchtrace.capture.fs_collector import _is_sensitive, SENSITIVE_FILE_PATTERNS


class TestIsSensitive:
    def test_env_file(self):
        assert _is_sensitive(".env") is True

    def test_env_dot_local(self):
        assert _is_sensitive(".env.local") is True

    def test_env_production(self):
        assert _is_sensitive(".env.production") is True

    def test_ssh_private_key(self):
        assert _is_sensitive("id_rsa") is True

    def test_ssh_ed25519(self):
        assert _is_sensitive("id_ed25519") is True

    def test_pem_file(self):
        assert _is_sensitive("server.pem") is True

    def test_key_file(self):
        assert _is_sensitive("private.key") is True

    def test_credentials_json(self):
        assert _is_sensitive("credentials.json") is True

    def test_service_account(self):
        assert _is_sensitive("service-account.json") is True

    def test_npmrc(self):
        assert _is_sensitive(".npmrc") is True

    def test_pypirc(self):
        assert _is_sensitive(".pypirc") is True

    def test_netrc(self):
        assert _is_sensitive(".netrc") is True

    def test_normal_python_file_not_sensitive(self):
        assert _is_sensitive("src/main.py") is False

    def test_normal_csv_not_sensitive(self):
        assert _is_sensitive("data/results.csv") is False

    def test_normal_json_not_sensitive(self):
        assert _is_sensitive("output/metrics.json") is False

    def test_normal_image_not_sensitive(self):
        assert _is_sensitive("output/plot.png") is False

    def test_env_in_subdirectory(self):
        assert _is_sensitive("config/.env") is True

    def test_nested_env(self):
        assert _is_sensitive("project/.env.local") is True

    def test_sensitive_patterns_not_empty(self):
        assert len(SENSITIVE_FILE_PATTERNS) > 10
