# 02: 线上撤掉旧通路

**What to build:** 发布之后，`/dataset/projects/...` 只服务页面。Caddy 不再靠「GET 且 `Accept` 含 `text/html`」区分页面和接口，也不再把这个前缀下的请求转给后端。接口只剩 `/dataset/api/...` 一个入口。不带 `/api` 的 `/dataset/health`、`/dataset/docs`、`/dataset/openapi.json` 照旧。发布后，使用网页的人在浏览器里看不出任何变化。

本机没有 Docker，Caddy 的改动只有在服务器上构建 `web` 镜像时才能验证，所以这张票包含发布。

**Blocked by:** 01: 前端走 `/dataset/api`，开发代理跟上

**Status:** done

- [x] Caddy 里去掉按 `Accept` 头把 `/projects*` 改成入口页面的匹配；转给后端的路径只剩 `/health`、`/docs`、`/openapi.json`；`/dataset/api/*` 的规则不变。
- [x] `/dataset/projects/...` 下的页面地址照常打开（首页、新建项目、项目里的各个页签），已有的书签不用换。
- [x] 不带页面 `Accept` 去请求 `/dataset/projects` 或 `/dataset/projects/<编号>/literature`，拿回的是入口页面的 HTML（200），不再是接口数据。
- [x] `/dataset/api/...` 照常；`/dataset/health` 返回 `{"status":"ok"}`（`web` 容器的健康检查依赖它）；`/dataset/docs` 能打开，Try it out 走 `/dataset/api`；`/dataset/openapi.json` 可取。
- [x] Caddyfile 顶部的注释，以及部署说明里「两个入口」「按 `Accept` 区分页面和接口」的说法改掉，只剩一个接口入口的说法。
- [x] 发布到 `tx1`（重建 `web`）：`caddy validate` 通过，两个容器都健康。
- [x] 发布后在浏览器里把前端功能走一遍，全部正常（同上一张票列的那一遍）。

不做：鉴权和 HTTPS、后端路由、`/dataset/redoc`。

## Comments

**2026-12-04 完成（提交 `3bdc32e`，评审修改 `2bf345b`）。**

- 15:22 发布到 `tx1`（`docker compose up -d --build web`）：`caddy validate` 通过，`web` 重建后健康，`backend` 没有动。旧的 web 镜像是 `bb0a70323d19`。
- 发布后对线上地址跑了 30 项入口检查，全部通过（发布前同一套检查有 8 项不过）：`/dataset/projects`、`/dataset/projects/<编号>/literature` 不带页面的 `Accept` 拿回入口页面（200）；`/dataset/api/...`、`/dataset/health`、`/dataset/docs`、`/dataset/openapi.json` 照常；线上前端是新的脚本，接口请求发到 `/dataset/api`。
- 浏览器里走了一遍线上：页面地址直接打开都正常（首页 `/dataset/`、新建项目、项目里的各个页签）；导入、检索、进详情再返回、改名和文献 metadata、删除都正常；结束时「测试项目」篇数回到 0，服务器上没留东西。`/dataset/docs` 里 Try it out 发到 `/dataset/api/projects`，200。
- 线上没有新建项目：接口不能删除项目，新建的会一直留在首页。这一步只在 `npm run dev` 下走过。
- 导入在浏览器工具里选不了文件，是经 `/dataset/api` 入口用 curl 导入的。
- `/dataset/projects` 本身没有页面路由，显示「这个页面不存在」，发布前后一样。
