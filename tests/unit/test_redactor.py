"""Tests for secret redaction."""
import pytest

from researchtrace.security.redactor import (
    LogRedactor,
    is_secret_env_var,
    redact_git_url,
)


class TestLogRedactor:
    def test_redact_api_key(self):
        redactor = LogRedactor()
        text = "api_key=sk-abc123def456ghi789jkl012mno345pqr"
        result = redactor.redact(text)
        assert "sk-abc123" not in result
        assert "REDACTED" in result

    def test_redact_bearer_token(self):
        redactor = LogRedactor()
        text = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abc123"
        result = redactor.redact(text)
        assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in result
        assert "REDACTED" in result

    def test_redact_openai_key(self):
        redactor = LogRedactor()
        text = "Using key sk-abcdefghijklmnopqrstuvwx"
        result = redactor.redact(text)
        assert "sk-abcdefghijklmnopqrstuvwx" not in result

    def test_redact_github_token(self):
        redactor = LogRedactor()
        text = "token: ghp_abcdefghijklmnopqrstuvwxyz1234567890"
        result = redactor.redact(text)
        assert "ghp_abcdefghijklmnopqrstuvwxyz1234567890" not in result

    def test_redact_aws_key(self):
        redactor = LogRedactor()
        text = "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"
        result = redactor.redact(text)
        assert "AKIAIOSFODNN7EXAMPLE" not in result

    def test_redact_password(self):
        redactor = LogRedactor()
        text = "password=mysecretpassword123"
        result = redactor.redact(text)
        assert "mysecretpassword123" not in result

    def test_redact_private_key(self):
        redactor = LogRedactor()
        text = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAK..."
        result = redactor.redact(text)
        assert "RSA PRIVATE KEY" not in result

    def test_disabled_redactor(self):
        redactor = LogRedactor(enabled=False)
        text = "api_key=sk-secret123"
        result = redactor.redact(text)
        assert result == text

    def test_redact_lines(self):
        redactor = LogRedactor()
        lines = [
            "Starting training...",
            "password=hunter2",
            "Epoch 1 complete",
        ]
        result = redactor.redact_lines(lines)
        assert result[0] == "Starting training..."
        assert "hunter2" not in result[1]
        assert result[2] == "Epoch 1 complete"

    def test_preserves_normal_text(self):
        redactor = LogRedactor()
        text = "Training loss: 0.231, accuracy: 0.934"
        result = redactor.redact(text)
        assert result == text

    def test_redact_secret_key(self):
        redactor = LogRedactor()
        text = "secret_key=my_secret_value_here"
        result = redactor.redact(text)
        assert "my_secret_value_here" not in result

    def test_redact_anthropic_key(self):
        redactor = LogRedactor()
        text = "using sk-ant-abcdefghijklmnopqrstuvwxyz12345678"
        result = redactor.redact(text)
        assert "sk-ant-abcdefghijklmnopqrstuvwxyz12345678" not in result

    def test_redact_database_url(self):
        redactor = LogRedactor()
        text = "postgres://admin:secret123@localhost:5432/mydb"
        result = redactor.redact(text)
        assert "secret123" not in result
        assert "REDACTED" in result

    def test_redact_google_key(self):
        redactor = LogRedactor()
        # AIza + 35 chars
        text = "key=AIzaSyA1234567890abcdefghijklmnopqrstuv"
        result = redactor.redact(text)
        assert "AIzaSyA1234567890abcdefghijklmnopqrstuv" not in result

    def test_custom_patterns(self):
        custom = [
            (r"CUSTOM_\d+", "[REDACTED_CUSTOM]"),
        ]
        import re
        patterns = [(re.compile(p), r) for p, r in custom]
        redactor = LogRedactor(custom_patterns=patterns)
        text = "id=CUSTOM_12345"
        result = redactor.redact(text)
        assert "CUSTOM_12345" not in result

    def test_redact_multiple_secrets(self):
        redactor = LogRedactor()
        text = "password=abc123 api_key=sk-abcdefghijklmnopqrstuvwxyz"
        result = redactor.redact(text)
        assert "abc123" not in result
        assert "sk-abcdefghijklmnopqrstuvwxyz" not in result

    def test_empty_string(self):
        redactor = LogRedactor()
        assert redactor.redact("") == ""

    def test_empty_lines(self):
        redactor = LogRedactor()
        assert redactor.redact_lines([]) == []


class TestIsSecretEnvVar:
    @pytest.mark.parametrize("name", [
        "OPENAI_API_KEY",
        "AWS_SECRET_ACCESS_KEY",
        "GITHUB_TOKEN",
        "DATABASE_PASSWORD",
        "AUTH_TOKEN",
        "PRIVATE_KEY",
    ])
    def test_secret_vars(self, name):
        assert is_secret_env_var(name) is True

    @pytest.mark.parametrize("name", [
        "PATH",
        "HOME",
        "USER",
        "PYTHONPATH",
        "LANG",
        "SHELL",
    ])
    def test_safe_vars(self, name):
        assert is_secret_env_var(name) is False

    @pytest.mark.parametrize("name", [
        "SESSION_ID",
        "SIGNING_KEY",
        "COOKIE_VALUE",
        "CREDENTIAL_FILE",
        "CERT_PATH",
    ])
    def test_more_secret_vars(self, name):
        assert is_secret_env_var(name) is True


class TestRedactGitUrl:
    def test_https_with_token(self):
        url = "https://ghp_abc123@github.com/user/repo.git"
        result = redact_git_url(url)
        assert "ghp_abc123" not in result
        assert "[REDACTED]" in result

    def test_clean_url_unchanged(self):
        url = "https://github.com/user/repo.git"
        result = redact_git_url(url)
        assert result == url

    def test_ssh_url(self):
        url = "ssh://user@github.com/user/repo.git"
        result = redact_git_url(url)
        assert "user@" not in result or "[REDACTED]" in result

    def test_http_with_password(self):
        url = "http://user:pass@gitlab.com/repo.git"
        result = redact_git_url(url)
        assert "pass" not in result
        assert "[REDACTED]" in result
