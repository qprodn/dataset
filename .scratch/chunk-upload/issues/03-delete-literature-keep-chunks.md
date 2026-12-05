# 03: 删除文献的可选保留参数

**What to build:** `DELETE /projects/{project_id}/literature/{literature_id}` 加 `keep_chunks` 查询参数，默认 `false`：默认连带删掉这篇文献的全部文本块和这些块的文本块 metadata（同一个事务，删除无残留）；写 `true` 时文本块留下，每块记着上传时的来源文献名称，不再挂回任何文献，本期没有能读到它们的接口。默认值与 ADR 0018 写的「默认不勾（保留）」相反，是有意反转，理由在 spec 和 ADR 0019 里。存量调用不带参数行为不变。

**Blocked by:** 02: 文本块模块与三个接口

**Status:** done

- [x] 默认删：204 之后块的路由 404；直查库块行 0、`owner_type='chunk'` 的 metadata 行 0。
- [x] `keep_chunks=true`：直查库块行还在、source_name 是文献名、块 metadata 行还在；块的路由随文献 404（不再可达）。
- [x] `keep_chunks` 不是布尔值（比如 `maybe`）：422，`detail` 是数组。
- [x] 从没传过块的文献照旧可删（向后兼容）。
- [x] 文献删掉之后再上传块：404。
- [x] 删除端点的中文说明写清两种语义；文档完整性测试通过。
- [x] 进程内测试覆盖以上每一条；现有测试全部通过；类型检查通过。

不做：读取保留块的任何接口（导出另做）、界面上的勾选。

## Comments

- 2026-12-05 03 完成：`e25ff81`。139 条测试全绿，pyright 干净（修了一处 fetchone 解包的 None 检查）。存量删除文献的测试全部原样通过，向后兼容。
