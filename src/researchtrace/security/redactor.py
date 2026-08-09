"""Secret redaction for logs and metadata."""
from __future__ import annotations

import re
from typing import Optional


# Patterns that likely contain secrets
_SECRET_PATTERNS = [
    # API keys and tokens
    (re.compile(r'(api[_-]?key|apikey)\s*[=:]\s*\S+', re.IGNORECASE), "[REDACTED_API_KEY]"),
    (re.compile(r'(access[_-]?token|auth[_-]?token|bearer)\s*[=:]\s*\S+', re.IGNORECASE), "[REDACTED_TOKEN]"),
    (re.compile(r'(secret[_-]?key|secret)\s*[=:]\s*\S+', re.IGNORECASE), "[REDACTED_SECRET]"),
    (re.compile(r'(password|passwd|pwd)\s*[=:]\s*\S+', re.IGNORECASE), "[REDACTED_PASSWORD]"),
    # Specific service patterns
    (re.compile(r'sk-[a-zA-Z0-9]{20,}'), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r'sk-ant-[a-zA-Z0-9-]{20,}'), "[REDACTED_ANTHROPIC_KEY]"),
    (re.compile(r'AIza[a-zA-Z0-9_-]{35}'), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r'ghp_[a-zA-Z0-9]{36}'), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r'gho_[a-zA-Z0-9]{36}'), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r'github_pat_[a-zA-Z0-9_]{20,}'), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r'AKIA[0-9A-Z]{16}'), "[REDACTED_AWS_KEY]"),
    # Bearer tokens in headers
    (re.compile(r'Bearer\s+[a-zA-Z0-9._-]{20,}', re.IGNORECASE), "Bearer [REDACTED]"),
    # Private keys
    (re.compile(r'-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----'), "[REDACTED_PRIVATE_KEY]"),
    # Database URLs with passwords
    (re.compile(r'(postgres|mysql|mongodb|redis)://[^:]+:[^@]+@', re.IGNORECASE), r'\1://[REDACTED]:[REDACTED]@'),
    # Generic high-entropy strings that look like tokens
    # (conservative: only match in known contexts)
]

# Environment variables that should never have their values recorded
_SECRET_ENV_PATTERNS = [
    "SECRET", "KEY", "TOKEN", "PASSWORD", "PASSWD", "PWD",
    "CREDENTIAL", "AUTH", "API_KEY", "ACCESS_KEY", "PRIVATE",
    "SIGNING", "CERT", "COOKIE", "SESSION",
]


class LogRedactor:
    """Redacts likely secrets from log output."""

    def __init__(self, enabled: bool = True, custom_patterns: Optional[list[tuple[re.Pattern[str], str]]] = None) -> None:
        self.enabled = enabled
        self.patterns = list(_SECRET_PATTERNS)
        if custom_patterns:
            self.patterns.extend(custom_patterns)

    def redact(self, text: str) -> str:
        """Redact likely secrets from text."""
        if not self.enabled:
            return text
        for pattern, replacement in self.patterns:
            text = pattern.sub(replacement, text)
        return text

    def redact_lines(self, lines: list[str]) -> list[str]:
        """Redact secrets from a list of log lines."""
        return [self.redact(line) for line in lines]


def is_secret_env_var(name: str) -> bool:
    """Check if an environment variable name suggests it contains a secret."""
    name_upper = name.upper()
    return any(pattern in name_upper for pattern in _SECRET_ENV_PATTERNS)


def get_safe_env_metadata() -> dict[str, str]:
    """Get safe (non-secret) environment metadata."""
    import os
    safe_vars = {}
    for key, value in os.environ.items():
        if not is_secret_env_var(key):
            # Additional check: don't record very long values (likely tokens)
            if len(value) < 500:
                safe_vars[key] = "present"
    return safe_vars


def redact_git_url(url: str) -> str:
    """Redact credentials from a Git remote URL."""
    url = re.sub(r'https?://[^@]+@', 'https://[REDACTED]@', url)
    url = re.sub(r'ssh://[^@]+@', 'ssh://[REDACTED]@', url)
    return url
