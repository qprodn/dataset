"""全流程测试的夹具：配置、HTTP 客户端、测试项目。"""

import re
from collections.abc import Generator, Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from .client import Api
from .config import E2EConfig, load_config
from .storage_fixtures import optional_storage, storage, storage_note  # noqa: F401
from .workspace import TEST_PROJECT_NAME, Case, Workspace, items_on_all_pages

@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """把每个阶段的报告记在用例上，夹具收尾时据此判断用例有没有通过。"""
    report = yield
    setattr(item, f"e2e_report_{report.when}", report)
    return report


@pytest.fixture
def case(request: pytest.FixtureRequest, workspace: Workspace) -> Iterator[Case]:
    """一个用例：它建的文献，用例成功就删掉，失败就留着现场，下次运行开始时清掉。"""
    label = re.sub(r"[^0-9A-Za-z_-]+", "-", request.node.name.removeprefix("test_")).strip("-")
    current = Case(workspace, label)
    yield current
    report = getattr(request.node, "e2e_report_call", None)
    if report is not None and report.passed:
        current.clean_up()


@pytest.fixture(scope="session")
def e2e_config() -> E2EConfig:
    return load_config()


@pytest.fixture(scope="session")
def api(e2e_config: E2EConfig) -> Iterator[Api]:
    client = Api(e2e_config.api_url)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="session")
def another_project_id(workspace: Workspace) -> str:
    """另一个真实项目的编号，只用来核对「别的项目里的文献当作不存在」。

    测试不往这个项目里写任何东西；线上只有「测试项目」一个项目时跳过。
    """
    projects = items_on_all_pages(workspace.api, "/projects")
    others = [
        project["id"] for project in projects if project["id"] != workspace.project_id
    ]
    if not others:
        pytest.skip(
            "线上只有「测试项目」一个项目，没有另一个真实项目可以用来核对跨项目访问。"
        )
    return others[0]


@pytest.fixture(scope="session", autouse=True)
def workspace(request: pytest.FixtureRequest, api: Api) -> Workspace:
    """找到测试项目，清掉上次留下的测试文献，记下运行开始时的篇数。"""
    projects: list[dict[str, Any]] = items_on_all_pages(api, "/projects")
    found = [project for project in projects if project["name"] == TEST_PROJECT_NAME]
    if len(found) != 1:
        pytest.exit(_project_problem(found), returncode=3)
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{uuid4().hex[:6]}"
    space = Workspace(api, found[0]["id"], run_id)
    swept = space.sweep_leftovers()
    space.baseline_count = space.literature_count()
    summary = f"e2e: {api.base_url}，测试项目 {space.project_id}，运行标识 {run_id}"
    if swept:
        summary += f"，清掉上次留下的 {swept} 篇"
    _say(request, summary)
    return space


def _project_problem(found: list[dict[str, Any]]) -> str:
    if not found:
        return (
            f"线上没有名称是「{TEST_PROJECT_NAME}」的项目。测试只在这个专用项目里动文献，"
            "先新建一个（POST /projects，名称就是它）再重跑；建错了可以 DELETE /projects/{project_id}?force_del=true 彻底删掉。"
        )
    ids = "、".join(project["id"] for project in found)
    return (
        f"线上有 {len(found)} 个名称是「{TEST_PROJECT_NAME}」的项目（{ids}），测试只认恰好一个。"
        "用 DELETE /projects/{project_id}?force_del=true 删到只剩一个，再重跑。"
    )


def _say(request: pytest.FixtureRequest, line: str) -> None:
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(line)
