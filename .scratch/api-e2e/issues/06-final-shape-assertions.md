# 06: 按最终形态补两条断言

**What to build:** 另外两件事上线之后，测试套件按最终的形态补齐：导入之后能下载原件并逐字节比对；旧的接口通路已经停用。补完之后，这套测试覆盖的就是完整的最终形态。

**Blocked by:** 01: 骨架和版本检查；`original-download` 的 03: 发布到 `tx1` 并在线上核对；`api-entry` 的 02: 线上撤掉旧通路

**Status:** ready-for-agent

- [ ] 导入后从 `/dataset/api/...` 下载原件：响应体和导入的逐字节相同；`Content-Type` 是按后缀记下的媒体类型；`Content-Disposition` 带导入时的原始文件名。请求不要求压缩（`Accept-Encoding: identity`），`Content-Length` 等于字节数。
- [ ] 原始文件名含中文时文件名正确；文献改名之后下载，文件名仍是导入时的那个。
- [ ] 删除之后下载返回 404。
- [ ] 下载时算一遍 SHA-256；有存储配置时和原件记录里记的比对一致。
- [ ] 不带页面 `Accept` 去请求旧通路（入口地址去掉 `/api` 之后的 `/dataset/projects` 和 `/dataset/projects/<编号>/literature`），拿回的是入口页面的 HTML，不是接口数据。
- [ ] 带页面 `Accept`（`text/html`）访问 `/dataset/projects`，拿回的是页面。
- [ ] `/dataset/health`、`/dataset/docs`、`/dataset/openapi.json` 仍可用（入口地址去掉 `/api`）。
- [ ] 对着线上跑，全部通过。

不做：界面上的下载按钮、断点续传。
