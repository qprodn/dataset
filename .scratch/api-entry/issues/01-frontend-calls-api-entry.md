# 01: 前端走 `/dataset/api`，开发代理跟上

**What to build:** 前端调后端时，所有接口请求都发到站点的 `/dataset/api/...` 下，不再发到和页面共用的 `/dataset/projects/...`。页面地址不变，仍然是 `/dataset/projects`、`/dataset/projects/new`、`/dataset/projects/:id` 及其下的页面。本地开发时（`npm run dev`）这些请求被开发服务器代理到本机后端，和线上走同一条通路。这一步可以单独上线：`/dataset/api` 入口已经在网上可用。

规则见 `../spec.md`。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 接口请求的地址是「站点基础路径 + `/api` + 接口路径」，所有接口函数都如此；页面路由的 `basename` 仍是站点基础路径。
- [x] 开发服务器把 `/dataset/api` 下的请求代理到本机后端，转之前去掉 `/dataset/api`，后端收到的不带前缀。
- [x] 开发服务器不再代理 `/dataset/projects`，也不再按 `Accept` 头区分页面和接口；页面导航由开发服务器自己回退到入口页面。
- [x] `npm run dev` 下把前端功能走一遍，全部正常：新建项目、项目列表和卡片上的篇数、进入项目、导入、文献检索（条件记在地址栏里，进详情再返回不丢）、取详情、改名称和文献 metadata、删除。
- [x] `npm run build` 和 `npm run lint` 通过。
- [x] 前端说明里关于开发代理的段落和实际一致。

不做：Caddy 的规则（下一张票）、页面地址、接口行为。

## Comments

**2026-12-04 完成（提交 `1d48556`，评审修改 `2bf345b`）。**

- 开发服务器的入口用 curl 核对过：`/dataset/api/...` 转给后端且去掉前缀（含导入的 multipart POST）；`/dataset/projects...` 不论 `Accept` 都拿回入口页面，后端一条也没收到。
- `npm run dev` 下在浏览器里走了一遍：新建项目、列表和卡片上的篇数、进入项目、检索（条件在地址栏里，进详情再返回不丢）、取详情、改名和文献 metadata、删除，都正常。导入这一步浏览器工具选不了文件，是经开发服务器的入口用 curl 导入的，导入表单只走到校验。
- `npm run build`、`npm run lint` 通过。
