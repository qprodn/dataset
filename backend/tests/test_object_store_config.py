import pytest

from dataset_backend.file.config import StorageConfigError, build_object_store
from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.file.s3 import S3ObjectStore


def test_default_store_is_the_local_directory(tmp_path) -> None:
    store = build_object_store({"FILE_STORAGE_ROOT": str(tmp_path)})

    assert isinstance(store, LocalObjectStore)


def test_s3_store_uses_the_configured_bucket() -> None:
    store = build_object_store(
        {
            "OBJECT_STORE": "s3",
            "S3_ENDPOINT_URL": "https://s3.example.test",
            "S3_BUCKET": "literature",
            "S3_ACCESS_KEY_ID": "key",
            "S3_SECRET_ACCESS_KEY": "secret",
        }
    )

    assert isinstance(store, S3ObjectStore)


def test_s3_store_requires_the_endpoint_bucket_and_keys() -> None:
    with pytest.raises(StorageConfigError, match="S3_BUCKET"):
        build_object_store(
            {
                "OBJECT_STORE": "s3",
                "S3_ENDPOINT_URL": "https://s3.example.test",
                "S3_ACCESS_KEY_ID": "key",
                "S3_SECRET_ACCESS_KEY": "secret",
            }
        )


def test_unknown_store_is_rejected() -> None:
    with pytest.raises(StorageConfigError, match="OBJECT_STORE"):
        build_object_store({"OBJECT_STORE": "disk"})
