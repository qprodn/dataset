# 02: 线上撤掉旧通路

**What to build:** 发布之后，`/dataset/projects/...` 只服务页面。Caddy 不再靠「GET 且 `Accept` 含 `text/html`」区分页面和接口，也不再把这个前缀下的请求转给后端。接口只剩 `/dataset/api/...` 一个入口。不带 `/api` 的 `/dataset/health`、`/dataset/docs`、`/dataset/openapi.json` 照旧。发布后，使用网页的人在浏览器里看不出任何变化。

本机没有 Docker，Caddy 的改动只有在服务器上构建 `web` 镜像时才能验证，所以这张票包含发布。

**Blocked by:** 01: 前端走 `/dataset/api`，开发代理跟上

**Status:** ready-for-agent

- [ ] Caddy 里去掉按 `Accept` 头把 `/projects*` 改成入口页面的匹配；转给后端的路径只剩 `/health`、`/docs`、`/openapi.json`；`/dataset/api/*` 的规则不变。
- [ ] `/dataset/projects/...` 下的页面地址照常打开（首页、新建项目、项目里的各个页签），已有的书签不用换。
- [ ] 不带页面 `Accept` 去请求 `/dataset/projects` 或 `/dataset/projects/<编号>/literature`，拿回的是入口页面的 HTML（200），不再是接口数据。
- [ ] `/dataset/api/...` 照常；`/dataset/health` 返回 `{"status":"ok"}`（`web` 容器的健康检查依赖它）；`/dataset/docs` 能打开，Try it out 走 `/dataset/api`；`/dataset/openapi.json` 可取。
- [ ] Caddyfile 顶部的注释，以及部署说明里「两个入口」「按 `Accept` 区分页面和接口」的说法改掉，只剩一个接口入口的说法。
- [ ] 发布到 `tx1`（重建 `web`）：`caddy validate` 通过，两个容器都健康。
- [ ] 发布后在浏览器里把前端功能走一遍，全部正常（同上一张票列的那一遍）。

不做：鉴权和 HTTPS、后端路由、`/dataset/redoc`。
