# 02: 文献检索分页

**What to build:** `GET /projects/{project_id}/literature` 接上同一套分页：参数与项目列表一致，total 是检索条件下的命中条数，排序改 `ORDER BY id DESC`。检索条件（名称子串、metadata 精确匹配、有这个键）原样保留，和分页共存。

**Blocked by:** 01: 分页约定 + 项目列表分页

**Status:** done

- [x] handler 带分页参数，响应模型换成包装对象，中文 description 齐全。
- [x] 仓储：筛选 SQL（unnest 反连接）不动，排序改 `id DESC`，加 LIMIT/OFFSET；total 用同一 WHERE 的 `COUNT(*)`，复用反连接条件。
- [x] 测试：对完整数组的断言（含检索那一大组）全部改成对 `items`；新增检索 + 分页组合用例：total 是命中条数、翻页遍历不重不漏、超页空 items。
- [x] 现有测试全部通过；类型检查通过。

不做：新增检索条件、metadata 行为变化、前端、e2e。

## Comments

- 2026-12-05 02 完成：`135e7d5`。112 个测试全绿，pyright 0 错误；OpenAPI 核对过：检索接口 7 个参数顺序正确（page、page_size 排最后），响应组 200/404/422 齐全。
- 实现时把筛选 WHERE 从 `list()` 抽成 `_MATCH_WHERE` 模块常量，列表和 COUNT 用同一段——两处各写一份迟早会漂移。
- 顺序敏感的既有用例（最新在前、重名两篇、检索名称子串、名称空白检索）在两次导入之间加了 2ms 间隔，理由同 01 号票 Comments。
