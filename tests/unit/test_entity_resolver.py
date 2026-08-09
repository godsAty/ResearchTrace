"""Tests for the EntityResolver."""
import pytest
from researchtrace.services.entity_resolver import (
    normalize_identifier,
    validate_uuid_format,
    to_canonical_uuid,
    strip_hyphens,
)


class TestNormalizeIdentifier:
    def test_strips_whitespace(self):
        assert normalize_identifier("  abc  ") == "abc"

    def test_lowercases(self):
        assert normalize_identifier("ABC") == "abc"


class TestValidateUuidFormat:
    def test_valid_canonical(self):
        assert validate_uuid_format("12345678-1234-1234-1234-123456789012") is True

    def test_valid_hex(self):
        assert validate_uuid_format("12345678123412341234123456789012") is True

    def test_invalid_chars(self):
        assert validate_uuid_format("12345678-1234-1234-1234-12345678901g") is False

    def test_too_short(self):
        assert validate_uuid_format("1234") is False

    def test_too_long(self):
        assert validate_uuid_format("1234567890123456789012345678901234") is False


class TestToCanonicalUuid:
    def test_hex_to_canonical(self):
        result = to_canonical_uuid("12345678123412341234123456789012")
        assert result == "12345678-1234-1234-1234-123456789012"

    def test_already_canonical(self):
        uuid_str = "12345678-1234-1234-1234-123456789012"
        result = to_canonical_uuid(uuid_str)
        assert result == "12345678-1234-1234-1234-123456789012"

    def test_short_string_unchanged(self):
        assert to_canonical_uuid("abc") == "abc"


class TestStripHyphens:
    def test_removes_hyphens(self):
        assert strip_hyphens("1234-5678") == "12345678"

    def test_no_hyphens(self):
        assert strip_hyphens("12345678") == "12345678"
