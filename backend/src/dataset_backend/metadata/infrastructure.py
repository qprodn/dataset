from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from dataset_backend.metadata.domain import MetadataOwner


def replace_entries(
    connection: psycopg.Connection[Any],
    owner: MetadataOwner,
    entries: Mapping[str, str],
) -> None:
    delete_entries(connection, owner)
    connection.execute(
        """
        INSERT INTO metadata.entry (owner_type, owner_id, key, value)
        SELECT %(owner_type)s, %(owner_id)s, item.entry_key, item.entry_value
        FROM unnest(%(keys)s::text[], %(values)s::text[]) AS item(entry_key, entry_value)
        """,
        {
            "owner_type": owner.type,
            "owner_id": owner.id,
            "keys": list(entries),
            "values": list(entries.values()),
        },
    )


def delete_entries(connection: psycopg.Connection[Any], owner: MetadataOwner) -> None:
    connection.execute(
        """
        DELETE FROM metadata.entry
        WHERE owner_type = %(owner_type)s AND owner_id = %(owner_id)s
        """,
        _params(owner),
    )


def load_entries(
    connection: psycopg.Connection[Any], owner: MetadataOwner
) -> dict[str, str]:
    with connection.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            """
            SELECT key, value FROM metadata.entry
            WHERE owner_type = %(owner_type)s AND owner_id = %(owner_id)s
            ORDER BY key
            """,
            _params(owner),
        ).fetchall()
    return {row["key"]: row["value"] for row in rows}


def load_many_entries(
    connection: psycopg.Connection[Any], owner_type: str, owner_ids: Sequence[UUID]
) -> dict[UUID, dict[str, str]]:
    with connection.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            """
            SELECT owner_id, key, value FROM metadata.entry
            WHERE owner_type = %(owner_type)s AND owner_id = ANY(%(owner_ids)s)
            ORDER BY key
            """,
            {"owner_type": owner_type, "owner_ids": list(owner_ids)},
        ).fetchall()
    entries: dict[UUID, dict[str, str]] = {}
    for row in rows:
        owner_id = row["owner_id"]
        if not isinstance(owner_id, UUID):
            raise TypeError("metadata owner ids must be uuids")
        entries.setdefault(owner_id, {})[row["key"]] = row["value"]
    return entries


def _params(owner: MetadataOwner) -> dict[str, object]:
    return {"owner_type": owner.type, "owner_id": owner.id}
