"""取原件：导入之后从入口下载，响应体和导入的逐字节相同，响应头是导入时记下的。

下载请求不要求压缩（Accept-Encoding: identity），经 Caddy 时 Content-Length 才等于字节数。
"""

import hashlib
import random
import re
from urllib.parse import unquote

import httpx
import pytest

from .checks import patched
from .client import describe
from .storage import Storage
from .workspace import Case, Workspace

_MEBIBYTE = 1024 * 1024
_IDENTITY = {"Accept-Encoding": "identity"}
_BODY = bytes(range(256)) * 16


def _download(workspace: Workspace, literature_id: str, size: int = 0) -> httpx.Response:
    return workspace.api.get(
        workspace.original_path(literature_id), headers=_IDENTITY, size_bytes=size
    )


def _extended_filename(disposition: str) -> str | None:
    """Content-Disposition 里 filename* 传的原名，没有就是 None。"""
    found = re.search(r"filename\*=UTF-8''([^;]+)", disposition)
    return unquote(found.group(1)) if found else None


@pytest.mark.parametrize(
    ("suffix", "media_type"),
    [
        (".pdf", "application/pdf"),
        (".doc", "application/msword"),
        (
            ".docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        (".txt", "text/plain"),
        (".md", "text/markdown"),
        (".json", "application/json"),
        (".jsonl", "application/x-ndjson"),
        (".PDF", "application/pdf"),
    ],
)
def test_download_returns_the_original_with_its_recorded_headers(
    case: Case, workspace: Workspace, suffix: str, media_type: str
) -> None:
    filename = f"original{suffix}"
    imported = case.imported(case.name(), filename, _BODY)

    response = _download(workspace, imported["id"], len(_BODY))

    assert response.status_code == 200, describe(response)
    assert response.content == _BODY
    assert response.headers["content-type"] == media_type
    assert response.headers["content-length"] == str(len(_BODY))
    assert response.headers["content-disposition"] == f'attachment; filename="{filename}"'


def test_download_names_a_chinese_file_by_filename_star(case: Case, workspace: Workspace) -> None:
    filename = "给水泵运行规程.pdf"
    imported = case.imported(case.name(), filename, _BODY)

    response = _download(workspace, imported["id"], len(_BODY))

    assert response.status_code == 200, describe(response)
    disposition = response.headers["content-disposition"]
    assert _extended_filename(disposition) == filename
    fallback = re.search(r'filename="([^"]*)"', disposition)
    assert fallback is not None, disposition
    assert fallback.group(1).isascii()


def test_download_keeps_the_file_name_recorded_at_import(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name("before"), "pump.txt", _BODY)
    patched(workspace, imported["id"], {"name": case.name("after")})

    response = _download(workspace, imported["id"], len(_BODY))

    assert response.status_code == 200, describe(response)
    assert response.headers["content-disposition"] == 'attachment; filename="pump.txt"'
    assert response.content == _BODY


def test_download_names_the_file_by_its_last_path_segment(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "锅炉/规程.txt", _BODY)

    response = _download(workspace, imported["id"], len(_BODY))

    assert response.status_code == 200, describe(response)
    assert response.content == _BODY
    disposition = response.headers["content-disposition"]
    assert _extended_filename(disposition) == "规程.txt"
    assert "锅炉" not in disposition


def test_download_after_delete_is_not_found(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "a.txt", _BODY)
    workspace.deleted(imported["id"])

    response = _download(workspace, imported["id"])

    assert response.status_code == 404, describe(response)
    assert response.json() == {"detail": f"literature {imported['id']} was not found"}


def test_a_multi_megabyte_original_downloads_byte_for_byte(
    case: Case, workspace: Workspace
) -> None:
    body = random.Random(20261204).randbytes(4 * _MEBIBYTE)
    imported = case.imported(case.name(), "big.txt", body)

    response = _download(workspace, imported["id"], len(body))

    assert response.status_code == 200, describe(response)
    assert response.headers["content-length"] == str(len(body))
    # 比长度和摘要：不一致时不把几 MB 的字节打进失败输出。
    assert (len(response.content), hashlib.sha256(response.content).hexdigest()) == (
        len(body),
        hashlib.sha256(body).hexdigest(),
    )


def test_the_downloaded_sha256_matches_the_recorded_one(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    imported = case.imported(case.name(), "a.txt", _BODY)

    response = _download(workspace, imported["id"], len(_BODY))

    assert response.status_code == 200, describe(response)
    digest = hashlib.sha256(response.content).hexdigest()
    assert digest == hashlib.sha256(_BODY).hexdigest()
    if optional_storage is not None:
        record = optional_storage.original_record(imported["original_id"])
        assert record is not None
        assert (record.sha256, record.size_bytes) == (digest, len(response.content))
