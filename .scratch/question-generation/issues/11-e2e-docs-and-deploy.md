# 11: 全流程测试、文档与发布核对

**What to build:** 全流程用例照 `.scratch/api-e2e/` 的机制写，分两组：

- **不调模型的 CRUD 全流程**：模型增删改查、选中模型、设置保存/恢复默认、GA 对整组替换/追加/启停/删除、问题手写新增/改文本/删除、项目级块列表和 `question_count`、删除文献和重传块的保护。
- **真正调模型的生成用例**：opt-in，只有配了 `E2E_MODEL_BASE_URL`、`E2E_MODEL_API_KEY`、`E2E_MODEL_NAME` 才跑，否则跳过；覆盖 GA 生成 5 对和单块问题生成（无对 + 一个启用对）。

`workspace` 加模型、设置、GA、问题、项目级块的路径方法；直查库只加 SELECT 方法（核对 GA 对、问题行、`ga_pair_id` 置空、无残留）。

文档：更新 `main.py` 的 DESCRIPTION 首段、404/422/502/504 约定、常见调用顺序、TAGS；`test_openapi` 通过。部署说明里补一句：模型配置存在库里，不新增环境变量；`E2E_MODEL_*` 只给全流程测试用。旧文档 `docs/easydataset-功能梳理.md` 里「关页面会中断批量任务」那句按源码订正（1.7.3 是服务端任务 + 恢复逻辑）。

最后把后端和前端发布到已部署的那一套服务上并在线上核对；更新 spec 和各票状态。

**Blocked by:** 06: 单块问题生成接口、07: 删文献和重传块时的问题保护、08: 前端设置页与顶栏模型切换、09: 前端文本块页与问题页、10: 前端 GA 对管理

**Status:** ready-for-agent

- [ ] e2e CRUD 全流程全绿；生成用例在未配 `E2E_MODEL_*` 时跳过，配了才跑。
- [ ] e2e 覆盖：模型 key 不回显、删除选中清空、设置恢复默认、GA 整组替换后问题 `ga_pair_id` 置空、删文献保护、重传保护、项目级块列表的 `question_count`。
- [ ] OpenAPI 中文标题和说明；`test_openapi` 通过；DESCRIPTION 的两个升序例外写明。
- [ ] 部署说明补模型配置和 `E2E_MODEL_*`；旧文档的批量任务说法订正。
- [ ] 全量 `pytest`、`pyright`、`npm run build`、`npm run lint` 通过。
- [ ] 发布到线上：容器健康、启动日志无报错；线上接口清单出现新接口；页面能打开设置、块、问题、GA 区块。
- [ ] spec 和各票状态更新；结束时测试项目篇数回到 baseline。

不做：答案、导出、别的新功能。

## Comments
