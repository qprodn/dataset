from uuid import uuid4

import pytest

from dataset_backend.file.domain import ObjectNotFound


def test_store_then_read_returns_the_same_bytes(file_service) -> None:
    stored = file_service.store(
        original_name="note.txt",
        media_type="text/plain",
        body=b"hello",
    )

    assert file_service.read(stored.id) == b"hello"
    loaded = file_service.get(stored.id)
    assert loaded.size_bytes == 5
    assert loaded.sha256 == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    assert loaded.original_name == "note.txt"
    assert loaded.media_type == "text/plain"


def test_store_then_open_streams_the_same_bytes(file_service) -> None:
    stored = file_service.store(
        original_name="note.txt",
        media_type="text/plain",
        body=b"hello",
    )

    loaded, stream = file_service.open(stored.id)

    assert loaded == stored
    with stream:
        assert stream.read(3) == b"hel"
        assert stream.read(3) == b"lo"
        assert stream.read(3) == b""


def test_delete_removes_the_stored_bytes(file_service) -> None:
    stored = file_service.store(
        original_name="note.txt",
        media_type="text/plain",
        body=b"hello",
    )

    file_service.delete(stored.id)

    with pytest.raises(ObjectNotFound):
        file_service.read(stored.id)


def test_delete_missing_object_succeeds(file_service) -> None:
    file_service.delete(uuid4())
