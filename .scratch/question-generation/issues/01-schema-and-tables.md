# 01: 建模型、设置、GA 对、问题四张表

**What to build:** schema 建好这次新增的落库位置：`project.model`、`project.setting`、`literature.ga_pair`、`question.question`，再给 `project.project` 加可空的 `selected_model_id`。四张表都无外键，归属和删除由应用层保证（照文献和文本块的先例）。约束照 spec 的表清单：空白 name/base_url/api_key/model_name/genre_title/audience_title/text 被 CHECK 拒绝；`ga_pair` 的 `(literature_id, pair_number)` 唯一；索引挂 project_id、literature_id、chunk_id、ga_pair_id。测试夹具的 TRUNCATE 两处加上四张表。

这是预重构，为后面的接口做准备，本身没有接口行为变化。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] `project.model` 八列齐全、无外键，空白 name/base_url/api_key/model_name 被拒。
- [x] `project.project.selected_model_id` 可空；老库启动时 `ADD COLUMN IF NOT EXISTS`，连续两次启动不报错。
- [x] `project.setting` 主键 `(project_id, key)`，value 非空列。
- [x] `literature.ga_pair` 十一列齐全，`(literature_id, pair_number)` 唯一，空白 genre_title/audience_title 被拒，is_active 默认 true。
- [x] `question.question` 六列齐全，空白 text 被拒，`ga_pair_id` 可空，三个索引都在。
- [x] 四张表都没有外键（直查 `pg_constraint`）。
- [x] conftest 两处 TRUNCATE 带上四张表。
- [x] schema 测试覆盖建表列清单、约束、唯一、老库幂等；现有测试全部通过；类型检查通过。

不做：任何接口、任何模型调用、GA 对和问题的读写。

## Comments

- 2026-12-07 01 完成：`e4bc32c`。157 条测试全绿，pyright 干净。
