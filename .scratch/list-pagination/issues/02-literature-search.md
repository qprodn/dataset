# 02: 文献检索分页

**What to build:** `GET /projects/{project_id}/literature` 接上同一套分页：参数与项目列表一致，total 是检索条件下的命中条数，排序改 `ORDER BY id DESC`。检索条件（名称子串、metadata 精确匹配、有这个键）原样保留，和分页共存。

**Blocked by:** 01: 分页约定 + 项目列表分页

**Status:** ready-for-agent

- [ ] handler 带分页参数，响应模型换成包装对象，中文 description 齐全。
- [ ] 仓储：筛选 SQL（unnest 反连接）不动，排序改 `id DESC`，加 LIMIT/OFFSET；total 用同一 WHERE 的 `COUNT(*)`，复用反连接条件。
- [ ] 测试：对完整数组的断言（含检索那一大组）全部改成对 `items`；新增检索 + 分页组合用例：total 是命中条数、翻页遍历不重不漏、超页空 items。
- [ ] 现有测试全部通过；类型检查通过。

不做：新增检索条件、metadata 行为变化、前端、e2e。

## Comments
