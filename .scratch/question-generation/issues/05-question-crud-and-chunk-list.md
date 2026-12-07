# 05: 问题增删改查与项目级文本块列表

**What to build:** 新建 `question/` 四件套，加四个接口：

- `GET /projects/{project_id}/questions?literature_id=&chunk_id=&q=&page=&page_size=` 分页列出，按 id 升序（这是 DESCRIPTION 里「一律倒序」的例外，要写明）。每条带 `id`、`project_id`、`chunk_id`、`text`、`ga_pair`（可空，含 id/体裁标题/受众标题）、`source_name`、`literature_name`（文献已删则为空）、`created_at`。
- `POST /projects/{project_id}/questions` 手写新增，body `{chunk_id, text}`；块必须属于这个项目；`ga_pair_id` 为空；文本去首尾空白后不能是空的；201。
- `PATCH /projects/{project_id}/questions/{question_id}` 只改 `text`；`ga_pair_id` 不变；200。
- `DELETE /projects/{project_id}/questions/{question_id}` 硬删，204。

再加项目级文本块列表：

- `GET /projects/{project_id}/chunks?literature_id=&has_questions=&page=&page_size=` 分页，按 `literature_id`（空值在后）、`id` 升序。每块带原有字段，再加 `question_count` 和当前 `literature_name`（文献已删则为空）。`has_questions=false` 就是「还没有问题」。这个列表也是按 id 升序的例外，要写明。

手写新增允许和已有问题文本重复（人明确写的，不自动去重）；生成接口的去重在 06 号票。

接口文档照现有约定：中文标题、校验顺序表、出错对照；DESCRIPTION 首段、常见调用顺序、TAGS 同步改。

**Blocked by:** 01: 建模型、设置、GA 对、问题四张表

**Status:** done

- [x] 问题列表：分页；按 id 升序；`literature_id`、`chunk_id`、`q` 三个筛选可组合；`q` 对问题文本模糊匹配。
- [x] 问题响应带 `ga_pair`、`source_name`、`literature_name`；GA 对不存在时为空；文献删除后 `literature_name` 为空但 `source_name` 还在。
- [x] 手写新增：201；块属于别的项目 404；空白文本 422；允许重复文本。
- [x] 改文本：200；只改 `text`；`ga_pair_id` 不变；空白文本 422。
- [x] 删除：204；删第二次 404。
- [x] 项目级块列表：分页；按 `literature_id` 空值在后、`id` 升序；`question_count` 正确；`has_questions=false` 只回零问题的块；`literature_id` 只回该文献的块。
- [x] 越权即不存在：跨项目的问题、块、文献都 404。
- [x] OpenAPI 中文标题和说明；文档完整性测试通过。
- [x] 进程内测试覆盖以上每一条；现有测试全部通过；类型检查通过。

不做：问题生成（06 号票）、删除约束（07 号票）、前端。

## Comments

- 2026-12-07 05 完成：`5b3e5ef`。191 条测试全绿，pyright 干净。
