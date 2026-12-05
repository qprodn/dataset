from dataclasses import dataclass
from uuid import UUID

CHUNK = "chunk"
LITERATURE = "literature"


@dataclass(frozen=True)
class MetadataOwner:
    type: str
    id: UUID
