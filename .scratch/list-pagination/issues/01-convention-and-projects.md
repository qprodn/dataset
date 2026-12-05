# 01: 分页约定 + 项目列表分页

**What to build:** 先把分页约定写进接口文档总述，再给项目列表落地。`GET /projects` 带 `page`、`page_size`，响应从裸数组换成 `{"items": [...], "total", "page", "page_size"}`，排序改成 `ORDER BY id DESC`。分页参数的解析校验做成共享模块，文献检索下一张票直接用。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `main.py` 接口文档总述的「约定」段写明分页：参数与默认/上限、响应包装、排序（按 id 倒序，uuid7 新的在前）、越界 422、超页空 items；分组说明和「常见的调用顺序」第 3 步措辞同步。
- [ ] 共享分页模块：`PageParams`（page 默认 1、page_size 默认 20 上限 100），越界抛错映射到 `errors.py` 新共享错误组，detail 英文固定为 `"page must be at least 1"`、`"page_size must be between 1 and 100"`，仿 `INVALID_ID` 的写法。
- [ ] `GET /projects` 带分页参数，响应模型 items + total/page/page_size，中文 description 齐全（`test_openapi.py` 校验）。
- [ ] 仓储：`ORDER BY id DESC LIMIT/OFFSET` + `COUNT(*)`；`literature_count` 只算本页项目。
- [ ] 测试：现有排序断言改成对 `items`；新增默认第一页、翻页、超页空 items、`page_size` 边界（1 和 100 过，0 和 101 报 422）、`page=0` 报 422、detail 原文逐字断言。
- [ ] 现有测试全部通过；类型检查通过。

不做：文献检索的分页（下一张票）、前端、e2e。

## Comments
