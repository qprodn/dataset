# 04: GA 对接口

**What to build:** 新建 `ga/` 四件套，在文献下面挂五个接口：

- `GET /projects/{project_id}/literature/{literature_id}/ga-pairs` 按 `pair_number` 列出。
- `PUT /projects/{project_id}/literature/{literature_id}/ga-pairs` 整组替换（一个事务：删旧对、按提交顺序重建，`pair_number` 从 1 起）；已有问题的 `ga_pair_id` 置空，问题保留。
- `POST /projects/{project_id}/literature/{literature_id}/ga-pairs/generate` AI 生成，body `{mode: "append" | "overwrite"}`；`append` 在现有对后面加 5 对，`overwrite` 整组替换。
- `PATCH /projects/{project_id}/literature/{literature_id}/ga-pairs/{ga_pair_id}` 改 `is_active`。
- `DELETE /projects/{project_id}/literature/{literature_id}/ga-pairs/{ga_pair_id}` 删除一对，问题的 `ga_pair_id` 置空。

AI 生成的输入是这篇文献所有文本块正文按 id 拼接，截断到 50,000 字；没有块返回 422。用项目选中的模型，没选中返回 422。提示词照 EasyDataset 的中文版改：恰好 5 对，`genre` / `audience` 各带 `title`、`description`，排除视觉体裁，描述 2–3 句；输出语言跟项目设置：`en` 用英文版提示词，`source` / `zh` 用中文版，`source` 再加一句「用与原文相同的语言」。解析：剥代码块后按 JSON 数组读；解析失败或有效对不足 5 用 5 对通用兜底（中/英两版，按输出语言选）；多于 5 取前 5；模型调用本身失败返回 502，不写兜底、不重试。

文献列表加一个过滤参数 `without_ga_pairs=true`，只返回还没有任何 GA 对的文献，给批量补齐用。批量本身由前端逐篇调 `generate`（并发 3），这张只提供过滤。

接口文档照现有约定：中文标题、校验顺序表、出错对照；DESCRIPTION、常见调用顺序、TAGS 同步改。

**Blocked by:** 02: 模型配置与项目设置接口、03: 模型客户端与连通性测试

**Status:** ready-for-agent

- [ ] 列表按 `pair_number`；空文献是空数组。
- [ ] 整组替换：旧对消失、新对 `pair_number` 从 1 起；已有问题的 `ga_pair_id` 全部为空，问题还在（直查库核对）。
- [ ] AI 生成 5 对：成功时落 5 对、全部 `is_active=true`；`append` 加在现有后面（`pair_number` 接着排）；`overwrite` 替换。
- [ ] 解析失败 / 不足 5 对：用兜底补到 5；多于 5 取前 5；兜底按输出语言选中/英文版；提示词也按输出语言选版本。
- [ ] 模型调用失败：502，库里不新增对。
- [ ] 没有块：422；没有选中模型：422；跨项目文献：404。
- [ ] 启停：`PATCH` 只改 `is_active`；删除一对：204，引用它的问题 `ga_pair_id` 置空、问题还在。
- [ ] 文献列表 `without_ga_pairs=true` 只返回零对的文献；有停用对的文献不算「零对」。
- [ ] OpenAPI 中文标题和说明；文档完整性测试通过。
- [ ] 进程内测试覆盖以上每一条（fake 客户端按调用返回预设文本）；现有测试全部通过；类型检查通过。

不做：前端、问题生成、答案生成。

## Comments
