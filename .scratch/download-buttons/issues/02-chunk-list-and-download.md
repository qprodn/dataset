# 02: 文献详情页的文本块列表和每块下载

**What to build:** 文献详情页表单下方加一个只读的「文本块」区域。用现有的按文献列块接口列出这篇文献的全部文本块：正文单行预览、文本块 metadata、每块一个「下载」。点「下载」只把这一块的正文存成 `.txt`，文件名是 `{source_name}-{chunk_id}.txt`。不新增后端接口。

**Blocked by:** None (can start immediately)。和 01 改同一个页面文件，但两处互不依赖。

**Status:** ready-for-agent

- [ ] `frontend/src/api.ts` 新增 `Chunk` 类型和 `listProjectChunks(projectId, literatureId)`，调用 `GET /projects/{project_id}/literature/{literature_id}/chunks`。
- [ ] 文献详情页读取文献的同时读取文本块；文献读到之后表单可用，文本块区域独立显示「正在读取文本块。」。
- [ ] 文本块区域读取失败时只在区域里显示错误（`.miss`），上面的改名表单和删除照常可用。
- [ ] 区域标题是「文本块」，旁边显示「共 N 块」。
- [ ] 表格三列：正文（单行预览，CSS 截断）、文本块 metadata（`formatMetadata`，没有时显示「没有」）、操作（「下载」按钮）。
- [ ] 按接口返回的顺序展示，不重新排序、不编号。
- [ ] 没有块时显示「这篇文献还没有文本块。」。
- [ ] 「下载」用 `Blob([content], { type: "text/plain;charset=utf-8" })` + 临时 `<a download>`；内容逐字符等于 `content`，不加 BOM、不加换行、不带文本块 metadata。
- [ ] 文件名是 `{source_name}-{chunk_id}.txt`；`source_name` 里的 `\ / : * ? " < > |` 和 U+0000–U+001F 替换成 `_`；不改 `source_name` 本身。
- [ ] 新增 `frontend/src/download.ts`，放 `downloadText(fileName, content)` 和 `safeFileName(name)`。
- [ ] 区域只读：不改正文、不改文本块 metadata、不分页、不折叠。
- [ ] 区域放在表单和删除确认之后，避免长的块列表把删除确认推到下面。
- [ ] `npm run build` 和 `npm run lint` 通过。

不做：一次下载全部文本块、后端下载接口、文本块页签、正文手改/清洗、发布。

## Comments
