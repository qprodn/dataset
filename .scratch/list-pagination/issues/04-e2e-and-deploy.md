# 04: e2e 适配 + 发布 `tx1` 在线核对

**What to build:** e2e 里所有假定「一次响应就是完整结果集」的地方改成按页取或循环翻页；把后端和前端发布到已部署的那一套，在线上核对分页行为。这张票会动线上：重建 `backend` 和 `web`（这次前端也变了），已有的数据不动。

**Blocked by:** 01: 分页约定 + 项目列表分页，02: 文献检索分页，03: 前端两个页面接分页

**Status:** ready-for-agent

- [ ] `workspace.py`：找「测试项目」带 `page_size=100` 或循环翻页；`search()` 解析包装对象；`sweep_leftovers()` 循环翻页拿全量 `e2e-` 残留。
- [ ] `test_02_search.py`：检索断言改成对 `items`；`test_03_negative.py` 前后列表对比改成按页取。
- [ ] `.scratch/api-e2e/` 里涉及这两个列表接口的预期对齐新契约（6 张票停在 ready-for-agent，不会返工）。
- [ ] 单测、`test_openapi.py`、`npm run build` 全绿；`uv run --env-file .env.e2e pytest --e2e tests/e2e` 全绿。
- [ ] 发布：按部署说明同步仓库到 `tx1` 并重建 `backend` 和 `web`，沿用排除清单；容器健康，启动日志无报错，旧镜像按先例打回退标签。
- [ ] 线上核对：第一页默认 20、翻页、超页空 items、越界 422 的 detail 原文、检索条件下 total；接口文档总述里分页约定可见。核对完「测试项目」回到 0 篇。
- [ ] 票和 spec 标 done，Comments 记 commit，快进合回 `main`。

不做：别的功能、CI、性能压测。

## Comments
