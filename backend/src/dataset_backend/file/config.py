from collections.abc import Mapping
from pathlib import Path

from dataset_backend.file.domain import ObjectStore
from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.file.s3 import S3ObjectStore

_S3_SETTINGS = (
    "S3_ENDPOINT_URL",
    "S3_BUCKET",
    "S3_ACCESS_KEY_ID",
    "S3_SECRET_ACCESS_KEY",
)


class StorageConfigError(Exception):
    pass


def build_object_store(environ: Mapping[str, str]) -> ObjectStore:
    kind = environ.get("OBJECT_STORE", "local")
    if kind == "local":
        return LocalObjectStore(Path(environ.get("FILE_STORAGE_ROOT", "data/objects")))
    if kind == "s3":
        return _s3_store(environ)
    raise StorageConfigError(f"OBJECT_STORE must be local or s3, got {kind!r}")


def _s3_store(environ: Mapping[str, str]) -> S3ObjectStore:
    missing = [name for name in _S3_SETTINGS if not environ.get(name)]
    if missing:
        raise StorageConfigError("missing S3 settings: " + ", ".join(missing))
    return S3ObjectStore(
        endpoint_url=environ["S3_ENDPOINT_URL"],
        bucket=environ["S3_BUCKET"],
        access_key=environ["S3_ACCESS_KEY_ID"],
        secret_key=environ["S3_SECRET_ACCESS_KEY"],
        region=environ.get("S3_REGION", "us-east-1"),
        addressing_style=environ.get("S3_ADDRESSING_STYLE", "path"),
    )
