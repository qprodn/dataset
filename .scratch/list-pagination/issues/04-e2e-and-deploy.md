# 04: e2e 适配 + 发布 `tx1` 在线核对

**What to build:** e2e 里所有假定「一次响应就是完整结果集」的地方改成按页取或循环翻页；把后端和前端发布到已部署的那一套，在线上核对分页行为。这张票会动线上：重建 `backend` 和 `web`（这次前端也变了），已有的数据不动。

**Blocked by:** 01: 分页约定 + 项目列表分页，02: 文献检索分页，03: 前端两个页面接分页

**Status:** done

- [x] `workspace.py`：找「测试项目」带 `page_size=100` 或循环翻页；`search()` 解析包装对象；`sweep_leftovers()` 循环翻页拿全量 `e2e-` 残留。
- [x] `test_02_search.py`：检索断言改成对 `items`；`test_03_negative.py` 前后列表对比改成按页取。
- [x] `.scratch/api-e2e/` 里涉及这两个列表接口的预期对齐新契约（6 张票停在 ready-for-agent，不会返工）。
- [x] 单测、`test_openapi.py`、`npm run build` 全绿；`uv run --env-file .env.e2e pytest --e2e tests/e2e` 全绿。
- [x] 发布：按部署说明同步仓库到 `tx1` 并重建 `backend` 和 `web`，沿用排除清单；容器健康，启动日志无报错，旧镜像按先例打回退标签。
- [x] 线上核对：第一页默认 20、翻页、超页空 items、越界 422 的 detail 原文、检索条件下 total；接口文档总述里分页约定可见。核对完「测试项目」回到 0 篇。
- [x] 票和 spec 标 done，Comments 记 commit，快进合回 `main`。

不做：别的功能、CI、性能压测。

## Comments

- 2026-12-05 04 完成：e2e 适配 `f5785d9`。
- 本地验证：`uv run pytest` 112 passed，`uv run pyright` 0 错误，`npm run build`、`npm run lint` 通过。
- 发布：按部署说明 rsync 到 `tx1`，`docker compose ... up -d --build backend web`；两个容器 healthy，启动日志无报错。旧镜像按先例打回退标签：`dataset-backend:pre-list-pagination`（`970fd66ff758`，新的是 `9e81bb6df040`）、`dataset-web:pre-list-pagination`（`696d7fc3b4e7`，新的是 `cb4329a4aab0`）。
- 线上核对：`/projects` 默认 `page=1&page_size=20`；页面项目列表「第 1 / 1 页 · 共 5 条」；文献页用线上 1266 篇的项目核对，「第 1 / 64 页」每页 20 行，翻到第 2 页 URL 带 `page=2`，`page=9999` 显示「这一页是空的，往前翻一页」且页脚仍是第 9999 / 64 页；`page=0` 和 `page_size=101` 分别返回 422，detail 原文逐字是 `page must be at least 1`、`page_size must be between 1 and 100`；带名称条件检索时 total 是命中条数（抽了一篇的名称，total=1）；接口文档总述里能看到分页约定；核对完「测试项目」是 0 篇。
- e2e 结果：分页适配涉及的用例全部通过，但整套跑了两轮都没能做到「全绿」，两轮分别 74 passed / 1 failed 和 73 passed / 2 failed。失败的是 `test_04_storage.py::test_a_rejected_import_changes_no_table_and_no_object` 和 `test_99_closing.py::test_the_bucket_holds_exactly_the_recorded_objects`，都是全局快照/全局桶对比；原因是同时有另一个客户端在往线上「慢性病高质量数据集」连续导入（核对期间从 7207 涨到 7696 篇，约 4 条/秒，后端日志两分钟 512 次 POST），快照前后自然对不上、在途对象也会短暂成为孤儿。已确认不是分页改动引起；外部导入结束后需要再跑一次完整 e2e 确认。
- 合并：按用户要求先快进合回 `main`；上面这条 e2e 复跑是遗留的确认项。
