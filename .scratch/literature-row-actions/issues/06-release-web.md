# 06: 发布 `web` 到 tx1 并线上核对

**What to build:** 这次只改了前端，只重建 `web`。按部署说明把仓库同步到 tx1，发布前给旧的 web 镜像打回退标签，重建并启动 `web`；容器健康后在线上核对列表的三个按钮、详情页布局和删除确认弹窗。`backend` 不重建、不重启，已有的数据不动，线上不做真的删除。这张票会动线上：重建 `web` 的几秒里接口入口会中断。

**Blocked by:** 01, 02, 03, 05

**Status:** ready-for-human

- [ ] 本地全绿：`npm run build`、`npm run lint`。后端没动，不跑后端测试和 e2e。
- [ ] 发布前确认没有外部程序在导入（后端日志最近没有导入请求）。
- [ ] 按部署说明 rsync 到 tx1，沿用排除清单；发布前给旧的 web 镜像打回退标签 `dataset-web:pre-literature-row-actions`。
- [ ] 只重建 `web`：`docker compose -f deploy/compose.yaml up -d --build web`。`web` healthy，`backend` 没有被重启，启动日志无报错。
- [ ] 线上核对，不删任何已有的数据：文献列表两列、每行三个按钮、「操作」列靠右；「详情」进详情页是居中单列；「删除」弹出确认弹窗、默认勾上，取消后焦点回到那一行；「下载原件」的地址指向取原件接口。
- [ ] 记下回退办法：`docker tag dataset-web:pre-literature-row-actions dataset-web:local`，再 `docker compose -f deploy/compose.yaml up -d web`。
- [ ] 票和 spec 标 done，快进合回 `main` 并推送。

不做：重建 `backend`、线上删除、e2e 全量、CI。

## Comments
