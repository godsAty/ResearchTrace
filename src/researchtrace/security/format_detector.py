"""Artifact Format Detector.

Validates file formats beyond simple magic byte checks.
Distinguishes verified formats, mismatches, and unknown binaries.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional


class FormatStatus(str, Enum):
    """Status of format verification."""

    VERIFIED_FORMAT = "verified_format"          # Content matches claimed format
    FORMAT_MISMATCH = "format_mismatch"          # Extension doesn't match content
    STRUCTURE_INVALID = "structure_invalid"      # Header matches but structure broken
    TRUNCATED = "truncated"                      # File appears truncated
    KNOWN_UNVERIFIED = "known_unverified"        # Known format but can't fully verify
    UNKNOWN_BINARY = "unknown_binary"            # Unrecognized binary
    TEXT_DISGUISED_AS_BINARY = "text_disguised"  # Text content with binary extension
    NOT_CHECKED = "not_checked"                  # Not yet verified


@dataclass
class FormatResult:
    """Result of format detection."""

    status: FormatStatus
    detected_format: Optional[str] = None
    details: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "detected_format": self.detected_format,
            "details": self.details,
        }


class ArtifactFormatDetector:
    """Detects and validates file formats."""

    # Extension to format mapping
    _FORMAT_MAP = {
        ".png": "PNG",
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".gif": "GIF",
        ".webp": "WebP",
        ".bmp": "BMP",
        ".tiff": "TIFF",
        ".npy": "NumPy",
        ".npz": "NumPy Archive",
        ".parquet": "Parquet",
        ".feather": "Feather",
        ".hdf5": "HDF5",
        ".h5": "HDF5",
        ".csv": "CSV",
        ".tsv": "TSV",
        ".json": "JSON",
        ".jsonl": "JSONL",
        ".txt": "Text",
        ".log": "Text",
        ".py": "Python",
        ".pt": "PyTorch",
        ".pth": "PyTorch",
        ".onnx": "ONNX",
        ".pkl": "Pickle",
        ".pickle": "Pickle",
        ".joblib": "Joblib",
        ".safetensors": "SafeTensors",
    }

    def detect(self, file_path: Path, claimed_extension: str) -> FormatResult:
        """Detect and validate file format.

        Args:
            file_path: Path to the file
            claimed_extension: The file extension (e.g., ".png")
        """
        try:
            with open(file_path, "rb") as f:
                header = f.read(32)
        except (OSError, PermissionError):
            return FormatResult(
                status=FormatStatus.NOT_CHECKED,
                details="Cannot read file",
            )

        if len(header) == 0:
            return FormatResult(
                status=FormatStatus.STRUCTURE_INVALID,
                details="Empty file",
            )

        ext = claimed_extension.lower()

        # Check if text content disguised as binary
        if self._is_binary_extension(ext) and self._looks_like_text(header):
            return FormatResult(
                status=FormatStatus.TEXT_DISGUISED_AS_BINARY,
                detected_format="Text",
                details=f"Text content with {ext} extension",
            )

        # Verify specific formats
        if ext in (".png",):
            return self._verify_png(header, file_path)
        elif ext in (".jpg", ".jpeg"):
            return self._verify_jpeg(header, file_path)
        elif ext in (".gif",):
            return self._verify_gif(header)
        elif ext in (".webp",):
            return self._verify_webp(header)
        elif ext in (".npy",):
            return self._verify_npy(header)
        elif ext in (".npz",):
            return self._verify_npz(header)
        elif ext in (".parquet",):
            return self._verify_parquet(header, file_path)
        elif ext in (".hdf5", ".h5"):
            return self._verify_hdf5(header)
        elif ext in (".safetensors",):
            return self._verify_safetensors(header, file_path)
        elif ext in (".csv", ".tsv", ".json", ".jsonl", ".txt", ".log", ".py"):
            return FormatResult(
                status=FormatStatus.VERIFIED_FORMAT,
                detected_format=self._FORMAT_MAP.get(ext, ext),
                details="Text format",
            )
        elif ext in (".pt", ".pth", ".pkl", ".pickle", ".joblib", ".onnx"):
            # Known formats but can't fully verify structure
            return FormatResult(
                status=FormatStatus.KNOWN_UNVERIFIED,
                detected_format=self._FORMAT_MAP.get(ext, ext),
                details="Known format, structure not fully verified",
            )
        else:
            # Unknown extension
            if self._looks_like_text(header):
                return FormatResult(
                    status=FormatStatus.VERIFIED_FORMAT,
                    detected_format="Text",
                    details="Text content",
                )
            return FormatResult(
                status=FormatStatus.UNKNOWN_BINARY,
                details=f"Unknown format for {ext}",
            )

    def _is_binary_extension(self, ext: str) -> bool:
        """Check if extension typically contains binary data."""
        binary_exts = {
            ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff",
            ".npy", ".npz", ".parquet", ".feather", ".hdf5", ".h5",
            ".pt", ".pth", ".onnx", ".pkl", ".pickle", ".joblib", ".safetensors",
        }
        return ext in binary_exts

    def _looks_like_text(self, header: bytes) -> bool:
        """Check if content looks like text (no NUL bytes in first 32 bytes)."""
        return b"\x00" not in header

    def _verify_png(self, header: bytes, file_path: Path) -> FormatResult:
        """Validate PNG format with chunk scanning for IEND and trailing data."""
        if len(header) < 8:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="PNG", details="File too small for PNG")

        # Check PNG signature
        if header[:8] != b"\x89PNG\r\n\x1a\n":
            return FormatResult(
                status=FormatStatus.FORMAT_MISMATCH,
                detected_format="Not PNG",
                details="Invalid PNG signature",
            )

        # Check IHDR at offset 8
        if len(header) < 16:  # 8 sig + 4 length + 4 type minimum
            return FormatResult(
                status=FormatStatus.TRUNCATED,
                detected_format="PNG",
                details="Truncated IHDR",
            )

        ihdr_type = header[12:16]
        if ihdr_type != b"IHDR":
            return FormatResult(
                status=FormatStatus.STRUCTURE_INVALID,
                detected_format="PNG",
                details="Missing IHDR chunk",
            )

        # Read full file and scan for IEND chunk
        try:
            with open(file_path, "rb") as f:
                data = f.read()
        except (OSError, PermissionError):
            return FormatResult(
                status=FormatStatus.KNOWN_UNVERIFIED,
                detected_format="PNG",
                details="Valid PNG header, cannot read full file",
            )

        pos = 8
        found_iend = False
        end_pos = len(data)
        max_chunks = 1000  # Safety limit

        for _ in range(max_chunks):
            if pos + 8 > len(data):
                break
            chunk_len = int.from_bytes(data[pos:pos + 4], "big")
            chunk_type = data[pos + 4:pos + 8]

            if chunk_type == b"IEND":
                end_pos = pos + 12 + chunk_len  # length + type + data + CRC
                found_iend = True
                break

            pos += 12 + chunk_len  # length(4) + type(4) + data(chunk_len) + CRC(4)

        if not found_iend:
            return FormatResult(
                status=FormatStatus.STRUCTURE_INVALID,
                detected_format="PNG",
                details="No IEND chunk found",
            )

        # Check for trailing data after IEND
        if end_pos < len(data):
            trailing = data[end_pos:]
            # Check if trailing data contains text-like content (possible secret injection)
            try:
                text = trailing.decode("utf-8", errors="strict")
                if any(c.isalpha() for c in text[:100]):
                    return FormatResult(
                        status=FormatStatus.STRUCTURE_INVALID,
                        detected_format="PNG",
                        details=f"Trailing text data after IEND ({len(trailing)} bytes)",
                    )
            except UnicodeDecodeError:
                pass  # Binary trailing data is less suspicious

        return FormatResult(
            status=FormatStatus.VERIFIED_FORMAT,
            detected_format="PNG",
            details="Valid PNG with IEND",
        )

    def _verify_jpeg(self, header: bytes, file_path: Path) -> FormatResult:
        """Verify JPEG format: SOI marker + structure."""
        if len(header) < 4:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="JPEG")

        if header[:2] != b"\xff\xd8":
            return FormatResult(
                status=FormatStatus.FORMAT_MISMATCH,
                details="Missing JPEG SOI marker",
            )

        # Check for JFIF or EXIF marker
        if header[2:4] not in (b"\xff\xe0", b"\xff\xe1"):
            return FormatResult(
                status=FormatStatus.STRUCTURE_INVALID,
                detected_format="JPEG",
                details="Missing JFIF/EXIF marker",
            )

        return FormatResult(
            status=FormatStatus.VERIFIED_FORMAT,
            detected_format="JPEG",
            details="Valid JPEG header",
        )

    def _verify_gif(self, header: bytes) -> FormatResult:
        """Verify GIF format: signature + version."""
        if len(header) < 6:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="GIF")

        if header[:3] != b"GIF":
            return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Missing GIF signature")

        version = header[3:6]
        if version not in (b"87a", b"89a"):
            return FormatResult(status=FormatStatus.STRUCTURE_INVALID, detected_format="GIF")

        return FormatResult(status=FormatStatus.VERIFIED_FORMAT, detected_format="GIF")

    def _verify_webp(self, header: bytes) -> FormatResult:
        """Verify WebP format: RIFF container + WEBP marker."""
        if len(header) < 12:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="WebP")

        if header[:4] != b"RIFF":
            return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Missing RIFF header")

        if header[8:12] != b"WEBP":
            return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Not WebP format")

        return FormatResult(status=FormatStatus.VERIFIED_FORMAT, detected_format="WebP")

    def _verify_npy(self, header: bytes) -> FormatResult:
        """Verify NumPy .npy format by signature."""
        if len(header) < 6:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="NumPy")

        if header[:6] != b"\x93NUMPY":
            return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Missing NumPy signature")

        return FormatResult(status=FormatStatus.VERIFIED_FORMAT, detected_format="NumPy")

    def _verify_npz(self, header: bytes) -> FormatResult:
        """Verify NumPy .npz format (ZIP-based)."""
        if len(header) < 4:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="NPZ")

        if header[:2] != b"PK":
            return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Not a ZIP archive")

        # NPZ is a ZIP with .npy files -- can't fully verify without reading entries
        return FormatResult(
            status=FormatStatus.KNOWN_UNVERIFIED,
            detected_format="NPZ (ZIP-based)",
            details="ZIP header present, contents not verified",
        )

    def _verify_parquet(self, header: bytes, file_path: Path) -> FormatResult:
        """Verify Parquet format: PAR1 magic at start and end."""
        if len(header) < 4:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="Parquet")

        if header[:4] != b"PAR1":
            return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Missing Parquet magic")

        # Check file ends with PAR1
        try:
            file_size = file_path.stat().st_size
            if file_size >= 8:
                with open(file_path, "rb") as f:
                    f.seek(-4, 2)
                    footer = f.read(4)
                if footer == b"PAR1":
                    return FormatResult(
                        status=FormatStatus.VERIFIED_FORMAT,
                        detected_format="Parquet",
                        details="Valid Parquet header and footer",
                    )
        except (OSError, PermissionError):
            pass

        return FormatResult(
            status=FormatStatus.STRUCTURE_INVALID,
            detected_format="Parquet",
            details="Header present but footer missing",
        )

    def _verify_hdf5(self, header: bytes) -> FormatResult:
        """Verify HDF5 format by signature."""
        if len(header) < 8:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="HDF5")

        if header[:8] == b"\x89HDF\r\n\x1a\n":
            return FormatResult(status=FormatStatus.VERIFIED_FORMAT, detected_format="HDF5")

        return FormatResult(status=FormatStatus.FORMAT_MISMATCH, details="Missing HDF5 signature")

    def _verify_safetensors(self, header: bytes, file_path: Path) -> FormatResult:
        """SafeTensors: first 8 bytes are header length (little-endian uint64)."""
        if len(header) < 8:
            return FormatResult(status=FormatStatus.TRUNCATED, detected_format="SafeTensors")

        header_len = struct.unpack("<Q", header[:8])[0]
        file_size = file_path.stat().st_size

        if header_len > file_size:
            return FormatResult(
                status=FormatStatus.STRUCTURE_INVALID,
                detected_format="SafeTensors",
                details=f"Header length {header_len} exceeds file size {file_size}",
            )

        return FormatResult(
            status=FormatStatus.VERIFIED_FORMAT,
            detected_format="SafeTensors",
            details=f"Valid header length: {header_len} bytes",
        )
