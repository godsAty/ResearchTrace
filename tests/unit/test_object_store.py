"""Tests for the content-addressed object store."""
import hashlib
from pathlib import Path

import pytest

from researchtrace.storage.object_store import ObjectStore
from researchtrace.exceptions import StorageError


class TestObjectStore:
    def test_store_and_retrieve(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source = tmp_path / "test.txt"
        source.write_bytes(b"hello world")

        checksum = store.store(source)
        assert len(checksum) == 64  # SHA-256 hex

        retrieved = store.retrieve(checksum)
        assert retrieved.read_bytes() == b"hello world"

    def test_deduplication(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source1 = tmp_path / "a.txt"
        source2 = tmp_path / "b.txt"
        source1.write_bytes(b"same content")
        source2.write_bytes(b"same content")

        cs1 = store.store(source1)
        cs2 = store.store(source2)
        assert cs1 == cs2
        assert store.object_count() == 1

    def test_store_bytes(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        data = b"raw bytes data"
        checksum = store.store_bytes(data)
        expected = hashlib.sha256(data).hexdigest()
        assert checksum == expected

    def test_retrieve_missing_raises(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        with pytest.raises(StorageError):
            store.retrieve("nonexistent1234567890abcdef1234567890abcdef1234567890abcdef1234")

    def test_exists(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source = tmp_path / "test.txt"
        source.write_bytes(b"data")
        checksum = store.store(source)
        assert store.exists(checksum) is True
        assert store.exists("nonexistent" + "0" * 52) is False

    def test_total_size(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source = tmp_path / "test.txt"
        source.write_bytes(b"hello")
        store.store(source)
        assert store.total_size() > 0

    def test_checksum_path_layout(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source = tmp_path / "test.txt"
        source.write_bytes(b"test data")
        checksum = store.store(source)
        # First two chars should be directory
        expected_dir = tmp_path / "objects" / checksum[:2]
        assert expected_dir.is_dir()

    def test_store_bytes_deduplication(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        data = b"duplicate data"
        cs1 = store.store_bytes(data)
        cs2 = store.store_bytes(data)
        assert cs1 == cs2
        assert store.object_count() == 1

    def test_retrieve_bytes_stored(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        data = b"byte stored content"
        checksum = store.store_bytes(data)
        path = store.retrieve(checksum)
        assert path.read_bytes() == data

    def test_different_content_different_checksums(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        cs1 = store.store_bytes(b"content A")
        cs2 = store.store_bytes(b"content B")
        assert cs1 != cs2
        assert store.object_count() == 2

    def test_total_size_multiple_objects(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        store.store_bytes(b"hello")
        store.store_bytes(b"world")
        assert store.total_size() >= 10  # 5 + 5

    def test_creates_root_directory(self, tmp_path):
        store_dir = tmp_path / "new" / "nested" / "objects"
        assert not store_dir.exists()
        store = ObjectStore(store_dir)
        assert store_dir.exists()

    def test_compute_checksum(self, tmp_path):
        source = tmp_path / "data.bin"
        source.write_bytes(b"checksum test")
        expected = hashlib.sha256(b"checksum test").hexdigest()
        actual = ObjectStore._compute_checksum(source)
        assert actual == expected

    def test_store_empty_file(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source = tmp_path / "empty.txt"
        source.write_bytes(b"")
        checksum = store.store(source)
        assert len(checksum) == 64
        retrieved = store.retrieve(checksum)
        assert retrieved.read_bytes() == b""

    def test_store_large_file(self, tmp_path):
        store = ObjectStore(tmp_path / "objects")
        source = tmp_path / "large.bin"
        data = b"x" * 1_000_000  # 1 MB
        source.write_bytes(data)
        checksum = store.store(source)
        retrieved = store.retrieve(checksum)
        assert retrieved.read_bytes() == data
