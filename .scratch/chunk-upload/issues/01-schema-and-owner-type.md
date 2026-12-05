# 01: 建块表并扩 metadata 的 owner

**What to build:** schema 建好文本块的落库位置：`chunk` 模式、`chunk.chunk` 表（id、project_id、literature_id、source_name、content、created_at，无外键，归属由应用层保证），索引挂 literature_id。`metadata.entry` 的 owner_type CHECK 扩到 `'chunk'`（ADR 0016 预留的第二种主体）：新建库建表时一步到位，老库启动时 DROP 后重建同一个约束，幂等。测试夹具的 TRUNCATE 两处加上块表。

这是预重构，为后面的上传接口做准备，本身没有接口行为变化。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] `chunk.chunk` 六列齐全、无外键，content 拒空白（DB CHECK）。
- [x] `metadata.entry` 的 owner_type CHECK 认 `'chunk'`：老约束的库启动后能插入，连续两次启动不报错。
- [x] conftest 两处 TRUNCATE 带上 `chunk.chunk`。
- [x] schema 测试覆盖：建表列清单与无外键、老库扩值、幂等、空白 content 被拒。先例是现有的 schema 测试。
- [x] 现有测试全部通过；类型检查通过。

不做：任何接口（下一张票）、块 metadata 的读写（随上传接口来）。

## Comments

- 2026-12-05 01 完成：`0045434`。107 条测试全绿，pyright 干净。
