from dataclasses import dataclass
from uuid import UUID

LITERATURE = "literature"


@dataclass(frozen=True)
class MetadataOwner:
    type: str
    id: UUID
