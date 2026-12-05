"""全流程测试的配置：只从环境变量读，凭据不进仓库。"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

_STORAGE_SETTINGS = (
    "E2E_SSH_HOST",
    "E2E_DATABASE_URL",
    "E2E_S3_ENDPOINT_URL",
    "E2E_S3_BUCKET",
    "E2E_S3_ACCESS_KEY_ID",
    "E2E_S3_SECRET_ACCESS_KEY",
    "E2E_S3_REGION",
)


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class StorageConfig:
    """直查存储要用的配置：SSH 别名，和服务器上那套存储经隧道访问的地址。"""

    ssh_host: str
    database_url: str
    s3_endpoint_url: str
    s3_bucket: str
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_region: str


@dataclass(frozen=True)
class E2EConfig:
    api_url: str
    storage: StorageConfig | None
    storage_skip_reason: str
    slow: bool
    create_project: bool

    @property
    def api_path(self) -> str:
        """入口地址的路径部分，例如 /dataset/api。"""
        return urlsplit(self.api_url).path.rstrip("/")


def load_config(environ: Mapping[str, str] = os.environ) -> E2EConfig:
    api_url = environ.get("DATASET_API_URL", "").strip().rstrip("/")
    if not api_url:
        raise ConfigError("缺环境变量 DATASET_API_URL（接口入口，例如 http://<主机>/dataset/api）。")
    missing = [name for name in _STORAGE_SETTINGS if not environ.get(name)]
    storage = None
    if not missing:
        storage = StorageConfig(
            ssh_host=environ["E2E_SSH_HOST"],
            database_url=environ["E2E_DATABASE_URL"],
            s3_endpoint_url=environ["E2E_S3_ENDPOINT_URL"],
            s3_bucket=environ["E2E_S3_BUCKET"],
            s3_access_key_id=environ["E2E_S3_ACCESS_KEY_ID"],
            s3_secret_access_key=environ["E2E_S3_SECRET_ACCESS_KEY"],
            s3_region=environ["E2E_S3_REGION"],
        )
    reason = f"缺环境变量 {'、'.join(missing)}，直查存储的用例跳过" if missing else ""
    return E2EConfig(
        api_url=api_url,
        storage=storage,
        storage_skip_reason=reason,
        slow=_enabled(environ, "E2E_SLOW"),
        create_project=_enabled(environ, "E2E_CREATE_PROJECT"),
    )


def _enabled(environ: Mapping[str, str], name: str) -> bool:
    return environ.get(name, "").strip() == "1"
