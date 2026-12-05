"""直查存储：只读地看服务器上的数据库和对象存储，核对接口说的是不是真的。

数据库用只读会话，只执行 SELECT；对象存储只用读取和列举。测试不直接写存储。
"""

from dataclasses import dataclass
from typing import Any, LiteralString

import boto3
import psycopg
from botocore.config import Config
from botocore.exceptions import ClientError

from .config import StorageConfig

_MISSING_OBJECT_CODES = {"NoSuchKey", "404", "NotFound"}


@dataclass(frozen=True)
class LiteratureRow:
    project_id: str
    name: str
    original_id: str


@dataclass(frozen=True)
class OriginalRecord:
    original_name: str
    media_type: str
    size_bytes: int
    sha256: str
    storage_key: str


@dataclass(frozen=True)
class Snapshot:
    """一个项目在库里的行数和它在桶里的对象数，被拒绝的请求前后要一样。"""

    literature: int
    metadata_entries: int
    originals: int
    objects: int


class Storage:
    def __init__(self, config: StorageConfig) -> None:
        self._database_url = config.database_url
        self._bucket = config.s3_bucket
        self._s3 = boto3.client(
            "s3",
            endpoint_url=config.s3_endpoint_url,
            aws_access_key_id=config.s3_access_key_id,
            aws_secret_access_key=config.s3_secret_access_key,
            region_name=config.s3_region,
            config=Config(s3={"addressing_style": "path"}),
        )

    def _select(self, sql: LiteralString, **params: object) -> list[tuple[Any, ...]]:
        """在只读会话里执行一条 SELECT。会话带 default_transaction_read_only，写不进去。"""
        assert sql.lstrip().upper().startswith("SELECT"), "直查存储只执行 SELECT"
        with psycopg.connect(
            self._database_url,
            autocommit=True,
            options="-c default_transaction_read_only=on",
        ) as connection:
            return connection.execute(sql, params).fetchall()

    def literature_row(self, literature_id: str) -> LiteratureRow | None:
        rows = self._select(
            "SELECT project_id, name, original_id FROM literature.literature WHERE id = %(id)s::uuid",
            id=literature_id,
        )
        if not rows:
            return None
        project_id, name, original_id = rows[0]
        return LiteratureRow(str(project_id), name, str(original_id))

    def metadata_of(self, literature_id: str) -> dict[str, str]:
        """这篇文献在 metadata 表里的全部行，没有行就是空字典。"""
        rows = self._select(
            "SELECT key, value FROM metadata.entry"
            " WHERE owner_type = 'literature' AND owner_id = %(id)s::uuid",
            id=literature_id,
        )
        return {key: value for key, value in rows}

    def chunk_rows(self, literature_id: str) -> list[tuple[str, str]]:
        """这篇文献名下的块行 (source_name, content)，没有就是空列表。"""
        rows = self._select(
            "SELECT source_name, content FROM chunk.chunk WHERE literature_id = %(id)s::uuid",
            id=literature_id,
        )
        return [(row[0], row[1]) for row in rows]

    def chunk_metadata_count(self, literature_id: str) -> int:
        """这篇文献名下的块在 metadata 表里的行数。"""
        rows = self._select(
            "SELECT count(*) FROM metadata.entry WHERE owner_type = 'chunk'"
            " AND owner_id = ANY (SELECT id FROM chunk.chunk WHERE literature_id = %(id)s::uuid)",
            id=literature_id,
        )
        return rows[0][0]

    def original_record(self, original_id: str) -> OriginalRecord | None:
        rows = self._select(
            "SELECT original_name, media_type, size_bytes, sha256, storage_key"
            " FROM file.stored_object WHERE id = %(id)s::uuid",
            id=original_id,
        )
        if not rows:
            return None
        original_name, media_type, size_bytes, sha256, storage_key = rows[0]
        return OriginalRecord(original_name, media_type, size_bytes, sha256.strip(), storage_key)

    def recorded_keys(self) -> set[str]:
        """原件记录里的全部存储键。"""
        return {row[0] for row in self._select("SELECT storage_key FROM file.stored_object")}

    def snapshot(self, project_id: str) -> Snapshot:
        """这个项目在库里的行数和它在桶里的对象数，被拒绝的请求前后要一样。

        只看这个项目：线上可能有别的客户端在往别的项目里导入，全局计数会跟着变。
        对象也按这个项目的原件记录算；全局孤儿由收尾用例核对。
        """
        (counts,) = self._select(
            """
            SELECT
                (SELECT count(*) FROM literature.literature
                 WHERE project_id = %(project_id)s::uuid),
                (SELECT count(*) FROM metadata.entry
                 WHERE owner_type = 'literature'
                   AND owner_id IN (
                       SELECT id FROM literature.literature
                       WHERE project_id = %(project_id)s::uuid
                   )),
                (SELECT count(*) FROM file.stored_object
                 WHERE id IN (
                     SELECT original_id FROM literature.literature
                     WHERE project_id = %(project_id)s::uuid
                 ))
            """,
            project_id=project_id,
        )
        storage_keys = {
            row[0]
            for row in self._select(
                """
                SELECT stored.storage_key
                FROM file.stored_object AS stored
                JOIN literature.literature AS literature
                  ON literature.original_id = stored.id
                WHERE literature.project_id = %(project_id)s::uuid
                """,
                project_id=project_id,
            )
        }
        return Snapshot(
            literature=counts[0],
            metadata_entries=counts[1],
            originals=counts[2],
            objects=len(storage_keys & self.bucket_keys()),
        )

    def bucket_keys(self) -> set[str]:
        """桶里全部对象的键，只用列举。"""
        keys: set[str] = set()
        paginator = self._s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self._bucket):
            keys.update(item["Key"] for item in page.get("Contents", []))
        return keys

    def object_bytes(self, storage_key: str) -> bytes | None:
        """取一个对象的内容，只用读取；对象不存在返回 None。"""
        try:
            response = self._s3.get_object(Bucket=self._bucket, Key=storage_key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in _MISSING_OBJECT_CODES:
                return None
            raise
        return response["Body"].read()
