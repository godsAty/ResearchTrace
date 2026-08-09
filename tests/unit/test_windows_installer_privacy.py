"""Generic installer privacy scanning rules."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[2] / "packaging" / "windows" / "audit_installer.py"
SPEC = importlib.util.spec_from_file_location("audit_installer_test", MODULE_PATH)
assert SPEC and SPEC.loader
audit = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = audit
SPEC.loader.exec_module(audit)


@pytest.mark.parametrize(
    "value",
    [
        rb"C:\Users\OtherPerson\Documents\x",
        rb"D:/Users/Builder/work/x",
        rb"/home/runner/work/x",
        rb"/Users/buildbot/work/x",
        rb"file:///C:/Users/Alice/project/x",
        rb"file:///home/runner/project/x",
        rb"file:///Users/Alice/project/x",
    ],
)
def test_generic_user_path_shapes_are_detected(value: bytes) -> None:
    assert any(pattern.search(value) for pattern in audit.GENERIC_USER_PATH_PATTERNS)


@pytest.mark.parametrize(
    "value",
    [
        b"D:\\Desktop\\x",
        b"C:\\Temp\\x",
        b"C:\\Windows\\Temp\\x",
        b"AppData\\Local\\Temp\\x",
        b"/mnt/data/x",
        b"/tmp/x",
    ],
)
def test_build_path_shapes_are_detected(value: bytes) -> None:
    assert any(pattern.search(value) for pattern in audit.BUILD_PATH_PATTERNS)


@pytest.mark.parametrize(
    "value", [b"root", b"user", b"runner", b"project_root", b"current_user", b"runtime", b"Users"]
)
def test_plain_words_are_not_paths(value: bytes) -> None:
    assert not any(
        pattern.search(value)
        for pattern in (*audit.GENERIC_USER_PATH_PATTERNS, *audit.BUILD_PATH_PATTERNS)
    )


@pytest.mark.parametrize(
    "value",
    [
        b"ghp_abcdefghijklmnopqrstuvwxyz1234",
        b"sk-abcdefghijklmnop",
        b"Bearer abcdefghijklmnop",
        b"AKIAABCDEFGHIJKLMNOP",
        b"-----BEGIN PRIVATE KEY-----",
        b"postgresql://name:password@localhost/db",
    ],
)
def test_credential_shapes_are_detected(value: bytes) -> None:
    assert any(pattern.search(value) for pattern in audit.CREDENTIAL_PATTERNS)


def test_defensive_rule_literals_are_not_credential_hits() -> None:
    literals = rb"gh[pousr]_[A-Za-z0-9]{20,} sk-[A-Za-z0-9_-]{16,} AKIA[0-9A-Z]{16}"
    assert not any(pattern.search(literals) for pattern in audit.CREDENTIAL_PATTERNS)


def test_only_explicit_placeholders_are_security_rule_literals() -> None:
    assert audit.is_security_rule_literal("credential", b"postgresql://user:pass@")
    assert audit.is_security_rule_literal("path", b"C:\\Users\\<user>\\")
    assert audit.is_security_rule_literal("build", b"/tmp/")
    assert not audit.is_security_rule_literal("path", b"C:\\Users\\ActualBuilder\\")
    assert not audit.is_security_rule_literal("credential", b"postgresql://alice:realistic-secret@")


def test_macos_path_rule_is_case_sensitive_to_avoid_api_routes() -> None:
    assert any(
        pattern.search(b"/Users/Alice/project/") for pattern in audit.GENERIC_USER_PATH_PATTERNS
    )
    assert not any(
        pattern.search(b"/users/me/profile") for pattern in audit.GENERIC_USER_PATH_PATTERNS
    )


def test_verified_third_party_upstream_path_is_non_blocking_provenance() -> None:
    value = b"compiled at /home/giampaolo/monit.py"
    match = next(
        pattern.search(value)
        for pattern in audit.GENERIC_USER_PATH_PATTERNS
        if pattern.search(value)
    )
    assert match is not None
    assert (
        audit.classify_path_hit("path", value, match.group(), verified_third_party=True)
        == "third_party_upstream_provenance_path"
    )


def test_current_project_checkout_path_remains_blocking() -> None:
    value = rb"D:\Desktop\ExampleResearchTraceFixture\dist\runtime.pyd"
    match = next(
        pattern.search(value) for pattern in audit.BUILD_PATH_PATTERNS if pattern.search(value)
    )
    assert match is not None
    assert (
        audit.classify_path_hit(
            "build",
            value,
            match.group(),
            verified_third_party=True,
            project_values=audit.value_variants([r"D:\Desktop\ExampleResearchTraceFixture"]),
        )
        == "project_checkout_path"
    )


def test_ordinary_example_route_is_not_reported_as_a_filesystem_path() -> None:
    value = b"https://example.invalid/examples/users/me/profile"
    assert not any(
        pattern.search(value)
        for pattern in (*audit.GENERIC_USER_PATH_PATTERNS, *audit.BUILD_PATH_PATTERNS)
    )
