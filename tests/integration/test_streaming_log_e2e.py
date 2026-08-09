"""Integration tests for streaming log in the run chain."""

from researchtrace.capture.streaming_log import (
    StreamingLogConfig,
    StreamingLogWriter,
    get_log_metadata,
    read_log_file,
    search_log_file,
    tail_log_file,
)


class TestStreamingLogE2E:
    def test_full_write_preserves_all_lines(self, tmp_path):
        """10000 lines should all be preserved."""
        config = StreamingLogConfig(project_root=tmp_path)
        writer = StreamingLogWriter("stdout", config, run_id="run-e2e")
        writer.start()
        for i in range(10000):
            writer.write_line(f"line {i}")
        count, size, path, checksum = writer.finalize()
        assert count == 10000
        assert path is not None
        assert checksum is not None
        lines, has_more, total = read_log_file(path, offset=0, limit=100000)
        assert len(lines) == 10000
        assert lines[0] == "line 0"
        assert lines[9999] == "line 9999"
        writer.cleanup()

    def test_project_internal_temp_location(self, tmp_path):
        """Temp files should be in project .researchtrace/tmp/logs/."""
        config = StreamingLogConfig(project_root=tmp_path)
        writer = StreamingLogWriter("stdout", config, run_id="run-e2e")
        writer.start()
        writer.write_line("test")
        count, size, path, checksum = writer.finalize()
        assert path is not None
        assert ".researchtrace" in str(path)
        assert "tmp" in str(path)
        assert "logs" in str(path)
        writer.cleanup()

    def test_finalize_includes_checksum(self, tmp_path):
        """finalize should return checksum."""
        config = StreamingLogConfig(project_root=tmp_path)
        writer = StreamingLogWriter("stdout", config, run_id="run-e2e")
        writer.start()
        writer.write_line("test line")
        count, size, path, checksum = writer.finalize()
        assert checksum is not None
        assert len(checksum) == 64  # SHA-256 hex
        writer.cleanup()

    def test_finalize_includes_line_count(self, tmp_path):
        """finalize should return correct line count."""
        config = StreamingLogConfig(project_root=tmp_path)
        writer = StreamingLogWriter("stderr", config, run_id="run-e2e")
        writer.start()
        for i in range(100):
            writer.write_line(f"line {i}")
        count, size, path, checksum = writer.finalize()
        assert count == 100
        writer.cleanup()

    def test_secret_redaction(self, tmp_path):
        """Secrets should be redacted."""
        config = StreamingLogConfig(redact=True, project_root=tmp_path)
        writer = StreamingLogWriter("stdout", config, run_id="run-e2e")
        writer.start()
        writer.write_line('api_key="sk-abcdefghijklmnopqrstuvwxyz123456"')
        writer.write_line("normal line")
        count, size, path, checksum = writer.finalize()
        assert count == 2
        if path:
            content = path.read_text()
            assert "sk-abcdefghijklmnopqrstuvwxyz123456" not in content
            assert "normal line" in content
            writer.cleanup()

    def test_tail_buffer(self, tmp_path):
        """Tail buffer should have last N lines."""
        config = StreamingLogConfig(tail_buffer_size=10, project_root=tmp_path)
        writer = StreamingLogWriter("stderr", config, run_id="run-e2e")
        writer.start()
        for i in range(100):
            writer.write_line(f"line {i}")
        tail = writer.get_tail(5)
        assert len(tail) == 5
        assert "line 99" in tail[-1]
        # Must finalize before cleanup on Windows
        count, size, path, checksum = writer.finalize()
        writer.cleanup()

    def test_empty_run_finalizes(self, tmp_path):
        """Empty run should finalize without errors."""
        config = StreamingLogConfig(project_root=tmp_path)
        writer = StreamingLogWriter("stdout", config, run_id="run-e2e")
        writer.start()
        count, size, path, checksum = writer.finalize()
        assert count == 0
        assert size == 0

    def test_no_trailing_newline(self, tmp_path):
        """Last line without newline should still be readable."""
        config = StreamingLogConfig(project_root=tmp_path)
        writer = StreamingLogWriter("stdout", config, run_id="run-e2e")
        writer.start()
        writer.write_line("line 1")
        writer.write_line("line 2 no newline")
        count, size, path, checksum = writer.finalize()
        lines, has_more, total = read_log_file(path)
        assert len(lines) == 2
        assert lines[1] == "line 2 no newline"
        writer.cleanup()


class TestLogFileOperations:
    def test_read_with_offset_limit(self, tmp_path):
        """read_log_file should support offset and limit."""
        path = tmp_path / "test.log"
        path.write_text("\n".join([f"line {i}" for i in range(100)]) + "\n")
        lines, has_more, total = read_log_file(path, offset=10, limit=5)
        assert len(lines) == 5
        assert lines[0] == "line 10"
        assert has_more is True
        assert total == 100

    def test_read_has_more_false(self, tmp_path):
        """has_more should be False when all lines returned."""
        path = tmp_path / "test.log"
        path.write_text("line 1\nline 2\n")
        lines, has_more, total = read_log_file(path, offset=0, limit=100)
        assert has_more is False
        assert total == 2

    def test_tail_returns_last_n(self, tmp_path):
        """tail_log_file should return last N lines."""
        path = tmp_path / "test.log"
        path.write_text("\n".join([f"line {i}" for i in range(100)]) + "\n")
        lines = tail_log_file(path, n=10)
        assert len(lines) == 10
        assert "line 99" in lines[-1]

    def test_search_finds_matches(self, tmp_path):
        """search_log_file should find matching lines."""
        path = tmp_path / "test.log"
        path.write_text("hello world\nfoo bar\nhello again\n")
        results = search_log_file(path, "hello")
        assert len(results) == 2
        assert results[0]["line_number"] == 1
        assert results[1]["line_number"] == 3

    def test_search_max_matches(self, tmp_path):
        """search should respect max_matches."""
        path = tmp_path / "test.log"
        path.write_text("\n".join(["match line"] * 1000) + "\n")
        results = search_log_file(path, "match", max_matches=10)
        assert len(results) == 10

    def test_get_log_metadata(self, tmp_path):
        """get_log_metadata should return all fields."""
        path = tmp_path / "test.log"
        path.write_text("line 1\nline 2\n")
        meta = get_log_metadata(path)
        assert meta["exists"] is True
        assert meta["line_count"] == 2
        assert meta["checksum"] is not None
        assert meta["size_bytes"] > 0

    def test_get_log_metadata_nonexistent(self, tmp_path):
        """get_log_metadata for non-existent file."""
        path = tmp_path / "nonexistent.log"
        meta = get_log_metadata(path)
        assert meta["exists"] is False
