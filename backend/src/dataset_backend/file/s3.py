from typing import BinaryIO
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from dataset_backend.file.domain import ObjectNotFound


class S3ObjectStore:
    def __init__(
        self,
        *,
        endpoint_url: str | None,
        bucket: str,
        access_key: str,
        secret_key: str,
        region: str,
        addressing_style: str,
    ) -> None:
        self._bucket = bucket
        client_args: dict[str, object] = {
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
            "region_name": region,
            "config": Config(s3={"addressing_style": addressing_style}),
        }
        if endpoint_url is not None:
            client_args["endpoint_url"] = endpoint_url
        self._client = boto3.client("s3", **client_args)

    def put(self, storage_key: str, body: bytes) -> None:
        self._client.put_object(Bucket=self._bucket, Key=storage_key, Body=body)

    def get(self, storage_key: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=storage_key)
        except ClientError as error:
            if _is_missing(error):
                raise ObjectNotFound(UUID(storage_key)) from error
            raise
        return response["Body"].read()

    def open(self, storage_key: str) -> BinaryIO:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=storage_key)
        except ClientError as error:
            if _is_missing(error):
                raise ObjectNotFound(UUID(storage_key)) from error
            raise
        return response["Body"]

    def delete(self, storage_key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=storage_key)


def _is_missing(error: ClientError) -> bool:
    info = error.response.get("Error", {})
    code = info.get("Code")
    status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in {"NoSuchKey", "404", "NotFound"} or status == 404
