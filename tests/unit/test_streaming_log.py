"""Tests for streaming log writer."""

from researchtrace.capture.streaming_log import StreamingLogConfig, StreamingLogWriter


class TestStreamingLogWriter:
    def test_write_and_finalize(self, tmp_path):
        writer = StreamingLogWriter(
            "stdout", StreamingLogConfig(project_root=tmp_path), run_id="run-1"
        )
        writer.start()
        writer.write_line("line 1")
        writer.write_line("line 2")
        writer.write_line("line 3")
        count, size, path, checksum = writer.finalize()
        assert count == 3
        assert size > 0
        assert path is not None
        assert path.exists()
        assert checksum is not None
        writer.cleanup()

    def test_tail_buffer(self, tmp_path):
        config = StreamingLogConfig(project_root=tmp_path, tail_buffer_size=5)
        writer = StreamingLogWriter("stdout", config, run_id="run-2")
        writer.start()
        for i in range(10):
            writer.write_line(f"line {i}")
        tail = writer.get_tail(3)
        assert len(tail) == 3
        assert "line 9" in tail[-1]
        writer.finalize()
        writer.cleanup()

    def test_redaction(self, tmp_path):
        config = StreamingLogConfig(project_root=tmp_path, redact=True)
        writer = StreamingLogWriter("stdout", config, run_id="run-3")
        writer.start()
        writer.write_line('api_key="sk-abcdefghijklmnopqrstuvwxyz123456"')
        count, size, path, checksum = writer.finalize()
        if path:
            content = path.read_text()
            assert "sk-abcdefghijklmnopqrstuvwxyz123456" not in content
            writer.cleanup()

    def test_finalize_returns_checksum(self, tmp_path):
        writer = StreamingLogWriter(
            "stdout", StreamingLogConfig(project_root=tmp_path), run_id="run-4"
        )
        writer.start()
        writer.write_line("test")
        count, size, path, checksum = writer.finalize()
        assert checksum is not None
        assert len(checksum) == 64
        writer.cleanup()

    def test_filename_contains_run_stream_and_random_nonce(self, tmp_path):
        config = StreamingLogConfig(project_root=tmp_path)
        first = StreamingLogWriter("stdout", config, run_id="run-identity")
        second = StreamingLogWriter("stdout", config, run_id="run-identity")
        first.start()
        second.start()
        try:
            assert first.path != second.path
            assert first.path.name.startswith("run-identity_stdout_")
            assert first.path.parent == tmp_path / ".researchtrace" / "tmp" / "logs"
        finally:
            first.finalize()
            second.finalize()
            first.cleanup()
            second.cleanup()
