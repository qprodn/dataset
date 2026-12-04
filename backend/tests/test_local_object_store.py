import tracemalloc
from pathlib import Path
from uuid import uuid4

import pytest

from dataset_backend.file.domain import ObjectNotFound, ObjectStore
from dataset_backend.file.infrastructure import LocalObjectStore


def test_put_then_open_reads_the_same_bytes_in_chunks(storage_root) -> None:
    store = _store(storage_root)
    key = str(uuid4())
    store.put(key, b"hello, world")

    with store.open(key) as stream:
        assert stream.read(5) == b"hello"
        assert stream.read(5) == b", wor"
        assert stream.read(5) == b"ld"
        assert stream.read(5) == b""


def test_open_missing_object_raises_not_found(storage_root) -> None:
    store = _store(storage_root)
    object_id = uuid4()

    with pytest.raises(ObjectNotFound) as raised:
        store.open(str(object_id))

    assert raised.value.object_id == object_id


def test_open_does_not_read_the_whole_object_into_memory(storage_root) -> None:
    store = _store(storage_root)
    key = str(uuid4())
    body = bytes(8 << 20)
    store.put(key, body)

    tracemalloc.start()
    try:
        with store.open(key) as stream:
            stream.read(1)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()

    assert peak < len(body) // 2


def _store(root: Path) -> ObjectStore:
    return LocalObjectStore(root)
