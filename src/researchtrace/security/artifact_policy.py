"""Artifact classification, privacy policy, and secret scanning.

This module determines how different types of files are handled during
experiment capture. It does NOT silently modify research artifacts —
instead it classifies, scans, and applies explicit policy decisions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

# Magic byte signatures for recognized binary formats
_MAGIC_SIGNATURES: dict[str, list[bytes]] = {
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".gif": [b"GIF87a", b"GIF89a"],
    ".webp": [b"RIFF"],  # RIFF....WEBP
    ".bmp": [b"BM"],
    ".tiff": [b"II\x2a\x00", b"MM\x00\x2a"],
    ".npy": [b"\x93NUMPY"],
    ".npz": [b"PK"],  # ZIP-based
    ".parquet": [b"PAR1"],
    ".feather": [b"ARROW1"],
    ".hdf5": [b"\x89HDF\r\n\x1a\n"],
    ".h5": [b"\x89HDF\r\n\x1a\n"],
    ".pt": [],  # PyTorch uses pickle, no fixed magic
    ".pth": [],
    ".pkl": [],
    ".pickle": [],
    ".joblib": [],
    ".safetensors": [],  # JSON header, no fixed magic
    ".onnx": [b"PK"],  # ZIP-based protobuf
}


def _validate_binary_format(file_path: Path, ext: str) -> tuple[bool, str]:
    """Validate that a file's content matches its claimed extension.

    Returns:
        (is_valid, reason)
    """
    signatures = _MAGIC_SIGNATURES.get(ext, [])

    # Extensions with no known magic bytes (model files etc.)
    if not signatures:
        # Cannot validate — be conservative
        return False, f"No magic signature available for {ext}"

    try:
        with open(file_path, "rb") as f:
            header = f.read(16)  # Read first 16 bytes

        for sig in signatures:
            if header[:len(sig)] == sig:
                return True, f"Magic signature matches {ext}"

        return False, f"Content does not match {ext} magic signature"
    except (OSError, PermissionError):
        return False, "Cannot read file for format validation"


from researchtrace.security.format_detector import ArtifactFormatDetector, FormatStatus


class ArtifactSensitivity(str, Enum):
    """Sensitivity level of an artifact."""
    PUBLIC = "public"           # Safe to store and export
    RESEARCH = "research"       # Research artifact, stored verbatim with disclosure
    TEXT_SCAN = "text_scan"     # Text file that needs secret scanning before copy
    SOURCE = "source"           # Source/config file, metadata only
    SENSITIVE = "sensitive"     # Credential/secret, blocked from capture
    UNKNOWN = "unknown"         # Unknown type, metadata only by default


class ArtifactDecision(str, Enum):
    """Policy decision for an artifact."""
    COPY_VERBATIM = "copy_verbatim"        # Copy as-is
    COPY_REDACTED = "copy_redacted"        # Copy after redaction
    METADATA_ONLY = "metadata_only"        # Record metadata/fingerprint only
    BLOCK = "block"                        # Do not read, hash, or copy


class ScanStatus(str, Enum):
    """Status of secret scanning."""
    CLEAN = "clean"
    SECRETS_FOUND = "secrets_found"
    TOO_LARGE = "too_large"
    READ_ERROR = "read_error"
    BINARY = "binary"
    UNSUPPORTED = "unsupported"
    NOT_SCANNED = "not_scanned"


@dataclass
class PrivacyDecision:
    """A policy decision for a specific file."""
    relative_path: str
    sensitivity: ArtifactSensitivity
    decision: ArtifactDecision
    reason: str
    scan_status: ScanStatus = ScanStatus.NOT_SCANNED
    scan_details: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "relative_path": self.relative_path,
            "sensitivity": self.sensitivity.value,
            "decision": self.decision.value,
            "reason": self.reason,
            "scan_status": self.scan_status.value,
            "scan_details": self.scan_details,
        }


# Extensions that are research artifacts (stored verbatim with disclosure)
_RESEARCH_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff",
    ".parquet", ".feather", ".hdf5", ".h5",
    # .json and .csv/.tsv removed — need scanning (can contain secrets)
    ".pt", ".pth", ".onnx", ".pb", ".pkl", ".pickle", ".joblib", ".safetensors",
    ".npy", ".npz",
}

# Recognized binary research formats — allowed verbatim without text scanning.
# These are inherently binary so text secret scanning does not apply; blocking
# them as "unknown binary" would incorrectly penalise legitimate research images
# and model checkpoints.
_RECOGNIZED_BINARY_RESEARCH = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff",
    ".pt", ".pth", ".onnx", ".pb", ".pkl", ".pickle", ".joblib", ".safetensors",
    ".npy", ".npz", ".parquet", ".feather", ".hdf5", ".h5",
}

# Extensions that are source/config (metadata only)
_SOURCE_EXTENSIONS = {
    ".py", ".pyx", ".pyi",
    ".js", ".ts", ".jsx", ".tsx",
    ".rs", ".go", ".c", ".cpp", ".h", ".hpp",
    ".java", ".kt", ".scala",
    ".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf",
    ".sh", ".bash", ".zsh", ".fish",
    ".bat", ".cmd", ".ps1",
    ".gitignore", ".gitattributes",
    ".dockerignore", "Dockerfile", "Makefile",
}

# Extensions that need secret scanning before copy
_TEXT_SCAN_EXTENSIONS = {
    ".txt", ".log", ".md", ".rst", ".tex",
    ".json", ".jsonl",
    ".csv", ".tsv",
    ".xml", ".html", ".htm",
}

# File basenames that are always sensitive
_SENSITIVE_BASENAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    ".npmrc", ".pypirc", ".netrc", ".htpasswd",
    "credentials", "credentials.json",
    "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
}

# Patterns for secret detection in text content
_SECRET_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|apikey)\s*[=:]\s*["\']?[\w-]{16,}'),
    re.compile(r'(?i)(secret|token|password|passwd|pwd)\s*[=:]\s*["\']?[\w-]{8,}'),
    re.compile(r'(?i)bearer\s+[\w.-]{20,}'),
    re.compile(r'sk-[a-zA-Z0-9]{20,}'),
    re.compile(r'ghp_[a-zA-Z0-9]{36}'),
    re.compile(r'AKIA[0-9A-Z]{16}'),
    re.compile(r'-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----'),
    re.compile(r'(?i)mysql://[^:]+:[^@]+@'),
    re.compile(r'(?i)postgres(ql)?://[^:]+:[^@]+@'),
]


class ArtifactClassifier:
    """Classifies files into sensitivity categories."""

    def classify(self, relative_path: str, size_bytes: int = 0) -> ArtifactSensitivity:
        """Classify a file based on its path and properties."""
        path = Path(relative_path)
        name = path.name.lower()
        ext = path.suffix.lower()

        # Check sensitive basenames
        if name in _SENSITIVE_BASENAMES or name.endswith(".pem") or name.endswith(".key"):
            return ArtifactSensitivity.SENSITIVE

        # Check if it's a research artifact
        if ext in _RESEARCH_EXTENSIONS:
            return ArtifactSensitivity.RESEARCH

        # Check if it's source code
        if ext in _SOURCE_EXTENSIONS:
            return ArtifactSensitivity.SOURCE

        # Check if it needs text scanning
        if ext in _TEXT_SCAN_EXTENSIONS:
            return ArtifactSensitivity.TEXT_SCAN

        return ArtifactSensitivity.UNKNOWN


class SecretScanner:
    """Scans text content for potential secrets."""

    def scan_text(self, content: str) -> tuple[bool, list[str]]:
        """Scan text content for secrets.

        Returns:
            (has_secrets, list_of_findings)
        """
        findings = []
        for pattern in _SECRET_PATTERNS:
            matches = pattern.findall(content)
            if matches:
                for match in matches[:5]:  # Limit findings
                    findings.append(f"Pattern matched: {pattern.pattern[:50]}...")

        return bool(findings), findings

    def scan_file(self, path: Path, max_bytes: int = 1_000_000) -> tuple[ScanStatus, list[str]]:
        """Scan a file for secrets."""
        try:
            file_size = path.stat().st_size
            if file_size > max_bytes:
                return ScanStatus.TOO_LARGE, [f"File size {file_size} exceeds scan limit {max_bytes}"]

            # Check if binary
            with open(path, "rb") as f:
                chunk = f.read(8192)
                if b"\x00" in chunk:
                    return ScanStatus.BINARY, ["File appears to be binary"]

            content = path.read_text(encoding="utf-8", errors="replace")
            has_secrets, findings = self.scan_text(content)
            if has_secrets:
                return ScanStatus.SECRETS_FOUND, findings
            return ScanStatus.CLEAN, []
        except (OSError, PermissionError) as e:
            return ScanStatus.READ_ERROR, [f"Could not read file: {e}"]


class ArtifactPolicy:
    """Determines the policy decision for classified artifacts."""

    def __init__(self, allow_sensitive: bool = False) -> None:
        self.allow_sensitive = allow_sensitive
        self.classifier = ArtifactClassifier()
        self.scanner = SecretScanner()
        self.format_detector = ArtifactFormatDetector()

    def decide(self, relative_path: str, size_bytes: int = 0, file_path: Optional[Path] = None) -> PrivacyDecision:
        """Make a policy decision for a file.

        Args:
            relative_path: Path relative to project root
            size_bytes: File size
            file_path: Absolute path for scanning (optional)
        """
        sensitivity = self.classifier.classify(relative_path, size_bytes)

        if sensitivity == ArtifactSensitivity.SENSITIVE:
            return PrivacyDecision(
                relative_path=relative_path,
                sensitivity=sensitivity,
                decision=ArtifactDecision.BLOCK,
                reason="Credential or sensitive file detected",
                scan_status=ScanStatus.NOT_SCANNED,
            )

        if sensitivity == ArtifactSensitivity.SOURCE:
            return PrivacyDecision(
                relative_path=relative_path,
                sensitivity=sensitivity,
                decision=ArtifactDecision.METADATA_ONLY,
                reason="Source/config file — metadata and fingerprint only",
                scan_status=ScanStatus.NOT_SCANNED,
            )

        # Check for recognized binary research formats
        ext = Path(relative_path).suffix.lower()
        if ext in _RECOGNIZED_BINARY_RESEARCH:
            if file_path and file_path.exists():
                format_result = self.format_detector.detect(file_path, ext)
                if format_result.status == FormatStatus.VERIFIED_FORMAT:
                    return PrivacyDecision(
                        relative_path=relative_path,
                        sensitivity=ArtifactSensitivity.RESEARCH,
                        decision=ArtifactDecision.COPY_VERBATIM,
                        reason=f"Verified {format_result.detected_format} format ({format_result.details})",
                        scan_status=ScanStatus.NOT_SCANNED,
                    )
                elif format_result.status == FormatStatus.KNOWN_UNVERIFIED:
                    # Known format but can't fully verify — allow with disclosure
                    return PrivacyDecision(
                        relative_path=relative_path,
                        sensitivity=ArtifactSensitivity.RESEARCH,
                        decision=ArtifactDecision.COPY_VERBATIM,
                        reason=f"Known format ({format_result.detected_format}) — not fully verified",
                        scan_status=ScanStatus.NOT_SCANNED,
                    )
                elif format_result.status == FormatStatus.TEXT_DISGUISED_AS_BINARY:
                    # Text content with binary extension — treat as text, scan for secrets
                    # Fall through to normal scanning logic below
                    pass
                else:
                    # FORMAT_MISMATCH, STRUCTURE_INVALID, TRUNCATED, UNKNOWN_BINARY
                    return PrivacyDecision(
                        relative_path=relative_path,
                        sensitivity=ArtifactSensitivity.SENSITIVE,
                        decision=ArtifactDecision.METADATA_ONLY,
                        reason=f"Format mismatch: {format_result.details}",
                        scan_status=ScanStatus.NOT_SCANNED,
                    )
            else:
                return PrivacyDecision(
                    relative_path=relative_path,
                    sensitivity=ArtifactSensitivity.RESEARCH,
                    decision=ArtifactDecision.METADATA_ONLY,
                    reason=f"Cannot validate {ext} format — no file access",
                    scan_status=ScanStatus.NOT_SCANNED,
                )

        # For RESEARCH, TEXT_SCAN, and UNKNOWN — all must be scanned
        if file_path and file_path.exists():
            scan_status, findings = self.scanner.scan_file(file_path)

            if scan_status == ScanStatus.CLEAN:
                return PrivacyDecision(
                    relative_path=relative_path,
                    sensitivity=sensitivity,
                    decision=ArtifactDecision.COPY_VERBATIM,
                    reason=f"Scanned clean ({sensitivity.value})",
                    scan_status=scan_status,
                )
            elif scan_status == ScanStatus.SECRETS_FOUND:
                decision = ArtifactDecision.COPY_VERBATIM if self.allow_sensitive else ArtifactDecision.METADATA_ONLY
                return PrivacyDecision(
                    relative_path=relative_path,
                    sensitivity=sensitivity,
                    decision=decision,
                    reason=f"Secrets detected in {sensitivity.value} file" + (" — use --allow-sensitive to override" if not self.allow_sensitive else ""),
                    scan_status=scan_status,
                    scan_details="; ".join(findings[:3]),
                )
            else:
                # FAIL-CLOSED: TOO_LARGE, READ_ERROR, BINARY, UNSUPPORTED → METADATA_ONLY
                decision = ArtifactDecision.COPY_VERBATIM if self.allow_sensitive else ArtifactDecision.METADATA_ONLY
                return PrivacyDecision(
                    relative_path=relative_path,
                    sensitivity=sensitivity,
                    decision=decision,
                    reason=f"Scan incomplete ({scan_status.value}) — defaulting to metadata-only",
                    scan_status=scan_status,
                    scan_details="; ".join(findings[:3]),
                )

        # Can't scan (no file path) — fail closed
        return PrivacyDecision(
            relative_path=relative_path,
            sensitivity=sensitivity,
            decision=ArtifactDecision.METADATA_ONLY,
            reason="Cannot scan — file path not available",
            scan_status=ScanStatus.NOT_SCANNED,
        )
