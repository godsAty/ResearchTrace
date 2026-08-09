"""Tests for ArtifactFormatDetector."""
import pytest
import base64
from pathlib import Path
from researchtrace.security.format_detector import ArtifactFormatDetector, FormatStatus


class TestFormatDetector:
    def setup_method(self):
        self.detector = ArtifactFormatDetector()

    def test_valid_png_detected(self, tmp_path):
        """Real 1x1 PNG should be VERIFIED_FORMAT."""
        png_data = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        path = tmp_path / "test.png"
        path.write_bytes(png_data)
        result = self.detector.detect(path, ".png")
        assert result.status == FormatStatus.VERIFIED_FORMAT

    def test_png_with_trailing_text_rejected(self, tmp_path):
        """PNG with trailing text should be STRUCTURE_INVALID."""
        png_data = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        path = tmp_path / "malicious.png"
        path.write_bytes(png_data + b"token=ghp_abcdefghijklmnopqrstuvwxyz1234567890")
        result = self.detector.detect(path, ".png")
        assert result.status == FormatStatus.STRUCTURE_INVALID
        assert "trailing" in result.details.lower() or "after" in result.details.lower()

    def test_fake_png_text_file(self, tmp_path):
        """Text file named .png should be TEXT_DISGUISED_AS_BINARY."""
        path = tmp_path / "fake.png"
        path.write_text("this is not a png file")
        result = self.detector.detect(path, ".png")
        assert result.status == FormatStatus.TEXT_DISGUISED_AS_BINARY

    def test_no_file_returns_not_checked(self, tmp_path):
        """Non-existent file should return NOT_CHECKED."""
        path = tmp_path / "missing.png"
        result = self.detector.detect(path, ".png")
        assert result.status == FormatStatus.NOT_CHECKED
