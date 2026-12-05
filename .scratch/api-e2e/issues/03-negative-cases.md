# 03: 反例

**What to build:** 在线上确认接口拒绝不合规的请求时，状态码和响应的形状和约定一致，而且被拒绝的导入不在项目里留下任何东西。

**Blocked by:** 01: 骨架和版本检查

**Status:** ready-for-agent

- [ ] 取不存在的项目返回 404，`detail` 是 `project <编号> was not found`。
- [ ] 在不存在的项目下列文献、导入文献：404。
- [ ] 取、改、删不存在的文献：404，`detail` 是 `literature <编号> was not found`。
- [ ] 越权即不存在：换一个不存在的项目编号，配上测试项目里真实存在的文献编号，取、改、删都返回 404，文献本身没变。
- [ ] 新建项目的名称是空白：422，`detail` 是 `name is required`；按页取完全部项目后对比，没有多出来。
- [ ] 导入时：名称空白 422（`name is required`）；原件类型不接受 422（`original type is not accepted`）；metadata 不是字符串键值对 422（`metadata must be an object of strings`）；metadata 不是 JSON 422（`metadata must be json`）。
- [ ] 导入时缺文件字段、缺名称字段：422，`detail` 是数组（框架校验）。
- [ ] 改文献时：名称空白 422；metadata 不是字符串键值对 422；带了不认识的键 422（`detail` 是数组）。被拒绝之后文献保持原样。
- [ ] 检索时 `metadata_key` 和 `metadata_value` 数量不等、只填一半：422，`detail` 都是 `metadata key and value must both be set`。
- [ ] 路径参数不是 UUID：422，`detail` 是数组，出错的位置在 `path`。
- [ ] 方法不对：对取单个文献的地址发 PUT，返回 405，带 `Allow` 头。
- [ ] 框架校验的 `detail` 只断言是数组和出错的位置，不比对英文文案。
- [ ] 每个被拒绝的导入之后，按页取完测试项目的文献列表，和之前一样。
- [ ] 对着线上跑，全部通过。

不做：名称里带 NUL 字符、超长的名称和 metadata（已知的问题，另行处理）。
