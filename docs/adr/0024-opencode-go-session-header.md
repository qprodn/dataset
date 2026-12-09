# OpenCode Go 的会话头按入口自动加，不存会话

OpenCode Go 的 OpenAI 兼容入口要求每个请求带 `x-opencode-session`，缺了直接返回 400 `MissingSessionID`。项目模型只存地址、密钥和模型名，没有放额外请求头的地方；为了一个供应商给模型配置加通用 header 字段，要同时改表、接口、前端和文档，代价大于收益。所以 `OpenAiLlmClientFactory` 按 `base_url` 识别 OpenCode Go（host 是 `opencode.ai` 且路径含 `/go/`），每次 `complete()` 用 `extra_headers` 现生成一个 uuid4 当会话号，并带固定的 `User-Agent`；不做会话存储，因为现在的生成都是一问一答，没有后续轮次。特判只在这个入口上生效，别的 OpenAI 兼容端点不受影响；以后要接第二个需要特殊头的供应商，再把这段换成模型配置上的通用 header 字段。
