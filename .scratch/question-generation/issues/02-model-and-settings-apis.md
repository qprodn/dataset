# 02: 模型配置与项目设置接口

**What to build:** 新建 `model/` 四件套（domain/application/infrastructure/http，照 literature 的布局），加五个接口：

- `GET /projects/{project_id}/models` 列出项目模型，响应不带 `api_key`。
- `POST /projects/{project_id}/models` 新建，201；第一个模型自动设为选中。
- `PATCH /projects/{project_id}/models/{model_id}` 改名称/地址/密钥/模型名；`api_key` 留空或没带表示不改；响应仍不带 key。
- `DELETE /projects/{project_id}/models/{model_id}` 删除，204；删的是当前选中模型时清空 `selected_model_id`。
- `PUT /projects/{project_id}/selected-model` 选中，body `{model_id}`，返回更新后的项目。

项目设置另加三个接口：

- `GET /projects/{project_id}/settings` 返回生效的问题提示词、`question_prompt_customized`、输出语言。
- `PATCH /projects/{project_id}/settings` 改提示词或语言；提示词必须同时含 `{{text}}` 和 `{{count}}`；语言只能是 `source` / `zh` / `en`。
- `DELETE /projects/{project_id}/settings/question-prompt` 恢复默认提示词，204。

默认提示词写在代码里（照 EasyDataset 的中文版改：保留答案能在原文找到、问题不重复、不问作者/章节/目录、不用「文中提到」这些约束，去掉 GA 和打标签段落）。项目只存覆盖值。模型名、地址、key、模型名都必填，去首尾空白后不能是空的。

接口文档照现有约定：中文标题、校验顺序表、出错对照；DESCRIPTION 首段、常见调用顺序、TAGS 分组同步改。错误顺序：项目 404 → 模型 404 → 422。

这一张只在进程内验证，不调模型。

**Blocked by:** 01: 建模型、设置、GA 对、问题四张表

**Status:** done

- [x] 列表：按 id 升序；响应里没有 `api_key` 字段。
- [x] 新建：201；第一个模型自动选中；第二个新增不改选中。
- [x] 修改：`api_key` 留空时原 key 不变（直查库核对）；改其他字段不影响 key。
- [x] 删除：204；删选中模型后 `selected_model_id` 为空；删非选中模型不影响。
- [x] 选中：模型属于别的项目或不存在 404；选中后 `GET /projects/{id}` 的 `selected_model_id` 变。
- [x] 设置：没自定义时返回代码里的默认提示词、`customized=false`、语言 `source`；改后 `customized=true`；恢复默认后回到默认值。
- [x] 提示词缺 `{{text}}` 或 `{{count}}` 422；语言不是三个值之一 422；空白名称/地址/key/模型名 422。
- [x] 越权即不存在：项目不存在、模型属于别的项目都 404，`detail` 原文与取一篇文献的先例一致。
- [x] OpenAPI：新接口中文标题、说明、参数描述齐全；文档完整性测试通过。
- [x] 进程内测试覆盖以上每一条；现有测试全部通过；类型检查通过。

不做：连通性测试（03 号票）、GA 对、问题、任何模型调用。

## Comments

- 2026-12-07 02 完成：`53ab858`。176 条测试全绿，pyright 干净。
