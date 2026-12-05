"""直查存储的夹具：开隧道、给出只读的存储访问；没有存储配置就跳过并说明原因。

在 conftest 里导入，让这里的夹具对 tests/e2e 下的用例可见。
"""

from collections.abc import Iterator
from contextlib import ExitStack

import pytest

from .config import E2EConfig
from .storage import Storage
from .tunnel import TunnelError, open_tunnel


@pytest.fixture(scope="session", autouse=True)
def storage_note(request: pytest.FixtureRequest, e2e_config: E2EConfig) -> None:
    """运行开始时说一句直查存储是跑还是跳过，跳过的原因不用加 -rs 就能看到。"""
    config = e2e_config.storage
    if config is None:
        line = f"e2e: {e2e_config.storage_skip_reason}"
    else:
        line = f"e2e: 直查存储经 ssh {config.ssh_host} 隧道只读访问数据库和对象存储"
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(line)


@pytest.fixture(scope="session")
def storage(e2e_config: E2EConfig) -> Iterator[Storage]:
    config = e2e_config.storage
    if config is None:
        pytest.skip(e2e_config.storage_skip_reason)
    stack = ExitStack()
    problem: str | None = None
    try:
        stack.enter_context(open_tunnel(config))
    except TunnelError as error:
        problem = str(error)
    if problem is not None:
        # 放在 except 外面报：在里面报，同一段说明会连同「During handling of the above exception」再印一遍。
        pytest.fail(problem, pytrace=False)
    with stack:
        yield Storage(config)


@pytest.fixture
def optional_storage(
    e2e_config: E2EConfig, request: pytest.FixtureRequest
) -> Storage | None:
    """有存储配置就给直查存储，没有就给 None：主流程的用例顺带多核对一步，没配置也照常跑。"""
    if e2e_config.storage is None:
        return None
    return request.getfixturevalue("storage")
