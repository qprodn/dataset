from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from dataset_backend.file.domain import ObjectNotFound
from dataset_backend.file.s3 import S3ObjectStore


def test_put_then_get_returns_the_same_bytes() -> None:
    with mock_aws():
        store = _store()
        key = str(uuid4())

        store.put(key, b"hello")

        assert store.get(key) == b"hello"


def test_delete_then_get_raises_not_found() -> None:
    with mock_aws():
        store = _store()
        key = str(uuid4())
        store.put(key, b"hello")

        store.delete(key)

        with pytest.raises(ObjectNotFound):
            store.get(key)


def test_delete_missing_key_succeeds() -> None:
    with mock_aws():
        store = _store()

        store.delete(str(uuid4()))


def test_missing_bucket_is_raised() -> None:
    with mock_aws():
        store = S3ObjectStore(
            endpoint_url=None,
            bucket="missing-bucket",
            access_key="test-key",
            secret_key="test-secret",
            region="us-east-1",
            addressing_style="path",
        )

        with pytest.raises(ClientError):
            store.put(str(uuid4()), b"hello")


def _store() -> S3ObjectStore:
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket="literature")
    return S3ObjectStore(
        endpoint_url=None,
        bucket="literature",
        access_key="test-key",
        secret_key="test-secret",
        region="us-east-1",
        addressing_style="path",
    )
