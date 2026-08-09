"""Tests for artifact classification and privacy policy."""
import pytest
from pathlib import Path

from researchtrace.security.artifact_policy import (
    ArtifactClassifier,
    ArtifactDecision,
    ArtifactPolicy,
    ArtifactSensitivity,
    ScanStatus,
    SecretScanner,
)


class TestArtifactClassifier:
    def setup_method(self):
        self.classifier = ArtifactClassifier()

    def test_image_is_research(self):
        assert self.classifier.classify("output/plot.png") == ArtifactSensitivity.RESEARCH

    def test_csv_needs_scan(self):
        assert self.classifier.classify("data/results.csv") == ArtifactSensitivity.TEXT_SCAN

    def test_model_is_research(self):
        assert self.classifier.classify("models/best.pt") == ArtifactSensitivity.RESEARCH

    def test_python_is_source(self):
        assert self.classifier.classify("src/main.py") == ArtifactSensitivity.SOURCE

    def test_toml_is_source(self):
        assert self.classifier.classify("config.toml") == ArtifactSensitivity.SOURCE

    def test_txt_needs_scan(self):
        assert self.classifier.classify("output/log.txt") == ArtifactSensitivity.TEXT_SCAN

    def test_log_needs_scan(self):
        assert self.classifier.classify("train.log") == ArtifactSensitivity.TEXT_SCAN

    def test_env_is_sensitive(self):
        assert self.classifier.classify(".env") == ArtifactSensitivity.SENSITIVE

    def test_pem_is_sensitive(self):
        assert self.classifier.classify("server.pem") == ArtifactSensitivity.SENSITIVE

    def test_key_is_sensitive(self):
        assert self.classifier.classify("private.key") == ArtifactSensitivity.SENSITIVE

    def test_ssh_key_is_sensitive(self):
        assert self.classifier.classify("id_rsa") == ArtifactSensitivity.SENSITIVE

    def test_unknown_is_unknown(self):
        assert self.classifier.classify("data.bin") == ArtifactSensitivity.UNKNOWN


class TestSecretScanner:
    def setup_method(self):
        self.scanner = SecretScanner()

    def test_clean_text(self):
        has, findings = self.scanner.scan_text("Hello world, this is normal text.")
        assert has is False

    def test_openai_key(self):
        has, findings = self.scanner.scan_text('api_key="sk-abcdefghijklmnopqrstuvwxyz123456"')
        assert has is True

    def test_github_token(self):
        has, findings = self.scanner.scan_text("token: ghp_abcdefghijklmnopqrstuvwxyz1234567890")
        assert has is True

    def test_aws_key(self):
        has, findings = self.scanner.scan_text("AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE")
        assert has is True

    def test_private_key(self):
        has, findings = self.scanner.scan_text("-----BEGIN RSA PRIVATE KEY-----\nMIIEowI...")
        assert has is True

    def test_password_assignment(self):
        has, findings = self.scanner.scan_text('password="mysecretpassword123"')
        assert has is True

    def test_bearer_token(self):
        has, findings = self.scanner.scan_text("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0")
        assert has is True


class TestArtifactPolicy:
    def setup_method(self):
        self.policy = ArtifactPolicy()

    def test_research_artifact_verbatim(self, tmp_path):
        """A valid PNG image should be stored verbatim."""
        # Write a minimal valid 1x1 PNG
        import base64
        minimal_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        path = tmp_path / "image.png"
        path.write_bytes(minimal_png)
        d = self.policy.decide("output/image.png", len(minimal_png), file_path=path)
        assert d.decision == ArtifactDecision.COPY_VERBATIM
        assert d.sensitivity == ArtifactSensitivity.RESEARCH

    def test_fake_png_with_secret_blocked(self, tmp_path):
        """A file named .png but containing text secrets should be blocked."""
        fake = tmp_path / "fake.png"
        fake.write_text('token=ghp_abcdefghijklmnopqrstuvwxyz1234567890')
        d = self.policy.decide("fake.png", 40, file_path=fake)
        # Should NOT be verbatim copy (either TEXT_DISGUISED or SECRETS_FOUND)
        assert d.decision != ArtifactDecision.COPY_VERBATIM

    def test_research_no_file_path_metadata_only(self):
        d = self.policy.decide("output/plot.png", 1000)
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.scan_status == ScanStatus.NOT_SCANNED

    def test_source_metadata_only(self):
        d = self.policy.decide("src/train.py", 5000)
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.sensitivity == ArtifactSensitivity.SOURCE

    def test_sensitive_blocked(self):
        d = self.policy.decide(".env", 100)
        assert d.decision == ArtifactDecision.BLOCK
        assert d.sensitivity == ArtifactSensitivity.SENSITIVE

    def test_unknown_metadata_only(self):
        d = self.policy.decide("data.bin", 1000)
        assert d.decision == ArtifactDecision.METADATA_ONLY

    def test_clean_text_verbatim(self, tmp_path):
        clean = tmp_path / "log.txt"
        clean.write_text("Training complete. Loss=0.05")
        d = self.policy.decide("log.txt", 30, file_path=clean)
        assert d.decision == ArtifactDecision.COPY_VERBATIM
        assert d.scan_status == ScanStatus.CLEAN

    def test_secret_text_metadata_only(self, tmp_path):
        secret = tmp_path / "output.txt"
        secret.write_text('api_key="sk-abcdefghijklmnopqrstuvwxyz123456"')
        d = self.policy.decide("output.txt", 50, file_path=secret)
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.scan_status == ScanStatus.SECRETS_FOUND

    def test_allow_sensitive_override(self, tmp_path):
        secret = tmp_path / "output.txt"
        secret.write_text('token="ghp_abcdefghijklmnopqrstuvwxyz1234567890"')
        policy = ArtifactPolicy(allow_sensitive=True)
        d = policy.decide("output.txt", 50, file_path=secret)
        assert d.decision == ArtifactDecision.COPY_VERBATIM

    def test_json_needs_scan_clean(self, tmp_path):
        jf = tmp_path / "config.json"
        jf.write_text('{"learning_rate": 0.001, "epochs": 10}')
        d = self.policy.decide("config.json", 40, file_path=jf)
        assert d.sensitivity == ArtifactSensitivity.TEXT_SCAN
        assert d.decision == ArtifactDecision.COPY_VERBATIM
        assert d.scan_status == ScanStatus.CLEAN

    def test_json_with_secret_blocked(self, tmp_path):
        jf = tmp_path / "config.json"
        jf.write_text('{"api_key": "sk-abcdefghijklmnopqrstuvwxyz123456"}')
        d = self.policy.decide("config.json", 50, file_path=jf)
        assert d.sensitivity == ArtifactSensitivity.TEXT_SCAN
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.scan_status == ScanStatus.SECRETS_FOUND

    def test_csv_needs_scan_clean(self, tmp_path):
        cf = tmp_path / "results.csv"
        cf.write_text("epoch,loss\n1,0.5\n2,0.3")
        d = self.policy.decide("results.csv", 25, file_path=cf)
        assert d.sensitivity == ArtifactSensitivity.TEXT_SCAN
        assert d.decision == ArtifactDecision.COPY_VERBATIM
        assert d.scan_status == ScanStatus.CLEAN

    def test_csv_with_secret_blocked(self, tmp_path):
        cf = tmp_path / "data.csv"
        cf.write_text("name,key\nadmin,AKIAIOSFODNN7EXAMPLE")
        d = self.policy.decide("data.csv", 40, file_path=cf)
        assert d.sensitivity == ArtifactSensitivity.TEXT_SCAN
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.scan_status == ScanStatus.SECRETS_FOUND

    def test_large_file_metadata_only(self, tmp_path):
        large = tmp_path / "big.txt"
        large.write_text("x" * 2_000_000)
        d = self.policy.decide("big.txt", 2_000_000, file_path=large)
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.scan_status == ScanStatus.TOO_LARGE

    def test_read_error_metadata_only(self, tmp_path):
        nonexistent = tmp_path / "missing.txt"
        d = self.policy.decide("missing.txt", 100, file_path=nonexistent)
        assert d.decision == ArtifactDecision.METADATA_ONLY
        assert d.scan_status == ScanStatus.NOT_SCANNED
