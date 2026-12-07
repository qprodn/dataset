# 03: 模型客户端与连通性测试

**What to build:** 新建 `llm/` 模块，定义两个 Protocol：`LlmClient`（`complete(prompt) -> str`）和 `LlmClientFactory`（按一条模型配置造客户端）。默认实现用官方 `openai` Python SDK 走 OpenAI 兼容接口：`base_url`、`api_key`、`model_name` 来自模型配置；超时 120 秒、SDK 默认重试 2 次、`temperature=0.7`、`max_tokens=8192` 固定。把 `openai` 加进 `pyproject.toml` 并锁版本。

`create_app` 加一个可注入的 `llm_client_factory` 参数，默认用真实工厂；测试传 fake。加连通性测试接口：`POST /projects/{project_id}/models/{model_id}/test`，用这条模型配置发一次最小 chat（比如让它回 `OK`），成功返回 200 和 `{ok: true, latency_ms}`；失败返回 502，`detail` 带上游状态码和简短原因，不带请求体、不带 key。连通性测试里超时也统一按 502 报；生成接口复用这套映射，超时 504、其他 502。

把上游异常收敛成两三类领域异常（超时、拒绝/鉴权、其他上游错误），HTTP 层统一映射：超时 504，其他 502；生成接口复用这套映射。

这一张只在进程内验证，用 fake 客户端。

**Blocked by:** 02: 模型配置与项目设置接口

**Status:** done

- [x] 工厂按模型配置造客户端；超时、重试、温度、最大输出按 spec 固定，不从环境变量读。
- [x] 连通性测试成功：200，`latency_ms` 是正数；失败：502，`detail` 不含 key 和请求体。
- [x] 项目不存在、模型属于别的项目：404。
- [x] `create_app` 默认工厂可用；测试能注入 fake，fake 能按顺序返回预设文本并记录提示词。
- [x] 上游异常映射：生成接口超时 → 504，其他 → 502；连通性测试统一 502；错误信息脱敏。
- [x] 进程内测试覆盖以上每一条；现有测试全部通过；类型检查通过。

不做：问题生成、GA 生成（后面的票用这个客户端）、前端。

## Comments

- 2026-12-07 03 完成：`826153b`。199 条测试全绿，pyright 干净。连通性测试的超时按 502，生成接口用同一个映射函数传 504。
