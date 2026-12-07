import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class GaPairNotFound(Exception):
    def __init__(self, ga_pair_id: UUID) -> None:
        self.ga_pair_id = ga_pair_id
        super().__init__(f"ga pair {ga_pair_id} was not found")


class InvalidGaPairField(Exception):
    def __init__(self, field: str) -> None:
        self.field = field
        super().__init__(f"{field} is required")


class LiteratureHasNoChunks(Exception):
    def __init__(self) -> None:
        super().__init__("literature has no chunks")


class ModelNotSelected(Exception):
    def __init__(self) -> None:
        super().__init__("no model is selected")


@dataclass(frozen=True)
class GaPair:
    id: UUID
    project_id: UUID
    literature_id: UUID
    pair_number: int
    genre_title: str
    genre_desc: str
    audience_title: str
    audience_desc: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class GaPairInput:
    """一对 GA 的输入：保存时校验，生成时也用同一个形状。"""

    genre_title: str
    audience_title: str
    genre_desc: str = ""
    audience_desc: str = ""
    is_active: bool = True


class GaPairRepository(Protocol):
    def list(self, project_id: UUID, literature_id: UUID) -> list[GaPair]: ...

    def list_active(
        self, project_id: UUID, literature_id: UUID
    ) -> list[GaPair]: ...

    def get(
        self, project_id: UUID, literature_id: UUID, ga_pair_id: UUID
    ) -> GaPair | None: ...

    def replace_all(
        self, project_id: UUID, literature_id: UUID, pairs: Sequence[GaPair]
    ) -> list[GaPair]: ...

    def append(
        self, project_id: UUID, literature_id: UUID, pairs: Sequence[GaPair]
    ) -> list[GaPair]: ...

    def set_active(
        self,
        project_id: UUID,
        literature_id: UUID,
        ga_pair_id: UUID,
        is_active: bool,
    ) -> GaPair | None: ...

    def delete(
        self, project_id: UUID, literature_id: UUID, ga_pair_id: UUID
    ) -> bool: ...


_THINK_BLOCK = re.compile(r"<think\b[^>]*>.*?</think\s*>", re.IGNORECASE | re.DOTALL)
_CODE_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.IGNORECASE | re.DOTALL)


def require_pair_input(value: GaPairInput) -> GaPairInput:
    """Trim and check the two titles; descriptions may be empty."""
    return GaPairInput(
        genre_title=require_title(value.genre_title, "genre_title"),
        genre_desc=value.genre_desc.strip(),
        audience_title=require_title(value.audience_title, "audience_title"),
        audience_desc=value.audience_desc.strip(),
        is_active=value.is_active,
    )


def require_title(value: str, field: str) -> str:
    cleaned = value.strip()
    if cleaned == "":
        raise InvalidGaPairField(field)
    return cleaned


def parse_generated_pairs(output: str) -> list[GaPairInput]:
    """Read the model output as a JSON array of genre/audience pairs.

    Think blocks and Markdown code fences are stripped first. Items without
    both titles are skipped instead of failing the whole generation.
    """
    cleaned = _THINK_BLOCK.sub("", output).strip()
    fenced = _CODE_FENCE.search(cleaned)
    if fenced is not None:
        cleaned = fenced.group(1).strip()
    items = _json_array(cleaned)
    if items is None:
        return []
    pairs: list[GaPairInput] = []
    for item in items:
        pair = _generated_pair(item)
        if pair is not None:
            pairs.append(pair)
    return pairs


def complete_generated_pairs(
    pairs: Sequence[GaPairInput], fallbacks: Sequence[GaPairInput]
) -> list[GaPairInput]:
    """Keep at most five pairs; pad a short result from the language's fallbacks."""
    complete = list(pairs[:5])
    if len(complete) < 5:
        complete.extend(fallbacks[len(complete) : 5])
    return complete


def _json_array(text: str) -> list[object] | None:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("[")
        end = text.rfind("]")
        if start == -1 or end <= start:
            return None
        try:
            value = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, list) else None


def _generated_pair(item: object) -> GaPairInput | None:
    if not isinstance(item, dict):
        return None
    genre = item.get("genre")
    audience = item.get("audience")
    if not isinstance(genre, dict) or not isinstance(audience, dict):
        return None
    genre_title = genre.get("title")
    audience_title = audience.get("title")
    if not isinstance(genre_title, str) or genre_title.strip() == "":
        return None
    if not isinstance(audience_title, str) or audience_title.strip() == "":
        return None
    genre_desc = genre.get("description", "")
    audience_desc = audience.get("description", "")
    return GaPairInput(
        genre_title=genre_title.strip(),
        genre_desc=genre_desc.strip() if isinstance(genre_desc, str) else "",
        audience_title=audience_title.strip(),
        audience_desc=audience_desc.strip() if isinstance(audience_desc, str) else "",
    )
