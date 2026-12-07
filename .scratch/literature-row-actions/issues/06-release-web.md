# 06: 发布 `web` 到 tx1 并线上核对

**What to build:** 这次只改了前端，只重建 `web`。按部署说明把仓库同步到 tx1，发布前给旧的 web 镜像打回退标签，重建并启动 `web`；容器健康后在线上核对列表的三个按钮、详情页布局和删除确认弹窗。`backend` 不重建、不重启，已有的数据不动，线上不做真的删除。这张票会动线上：重建 `web` 的几秒里接口入口会中断。

**Blocked by:** 01, 02, 03, 05

**Status:** done

- [x] 本地全绿：`npm run build`、`npm run lint`。后端没动，不跑后端测试和 e2e。
- [x] 发布前确认没有外部程序在导入（后端日志最近没有导入请求）。
- [x] 按部署说明 rsync 到 tx1，沿用排除清单；发布前给旧的 web 镜像打回退标签 `dataset-web:pre-literature-row-actions`。
- [x] 只重建 `web`：`docker compose -f deploy/compose.yaml up -d --build web`。`web` healthy，`backend` 没有被重启，启动日志无报错。
- [x] 线上核对，不删任何已有的数据：文献列表两列、每行三个按钮、「操作」列靠右；「详情」进详情页是居中单列；「删除」弹出确认弹窗、默认勾上，取消后焦点回到那一行；「下载原件」的地址指向取原件接口。
- [x] 记下回退办法：`docker tag dataset-web:pre-literature-row-actions dataset-web:local`，再 `docker compose -f deploy/compose.yaml up -d web`。
- [x] 票和 spec 标 done，快进合回 `main` 并推送。

不做：重建 `backend`、线上删除、e2e 全量、CI。

## Comments

- 2026-12-07 06 完成。
- 本地：`npm run build`、`npm run lint` 在 `main`（`9944cbb`）上通过。后端没动，没跑后端测试和 e2e。
- 发布前：后端日志最近 10 分钟、最近 1 分钟的导入请求都是 0，没有外部程序在写。
- 同步：按部署说明 rsync，沿用排除清单。先演练了一次，不删服务器上的任何文件；实际传的是 5 个前端源文件、`.scratch/literature-row-actions/`，以及工作区里未提交的 `GLOSSARY.md`（只是文档）。
- 回退标签：`dataset-web:pre-literature-row-actions`（`d5c8ec42a62e`），新的是 `952954ae61a2`。
- 只重建 `web`：`docker compose -f deploy/compose.yaml up -d --build web`，构建加替换共 11 秒。`backend` 全程是 `Running`，没有重启，核对时仍是 Up 42 hours；`web` healthy，日志里没有 error、fatal、panic；`/dataset/health` 和 `/dataset/api/health` 都返回 200。线上下发的资源是 `index-C1eM6XbU.js` 和 `index-CsoYzRhI.css`，和本地在 `main` 上的构建一致。
- 线上核对，只读，在「慢性病高质量数据集」（41076 篇）上：文献列表两列，「操作」列表头和按钮靠右，每行「详情」「下载原件」「删除」，名称是纯文字；页脚「第 1 / 2054 页 · 共 41076 条」；「下载原件」指向 `/dataset/api/…/original`；「详情」进详情页，页头和表单卡片在 200 到 1080 的居中一栏里（880 宽）；详情页页头的「删除」和列表行的「删除」都弹出确认弹窗，标题对得上那一篇，默认勾上，两行说明齐全，焦点在「取消」，弹窗在窗口居中；Esc 和「取消」都能关，焦点回到打开它的按钮。全程没有点确认按钮，核对后文献数仍是 41076。
- 线上没有做的：真的删除（不删已有数据）、「下载原件」的实际保存、连按两次 Esc。这三项只在本地临时环境里核对过，见 04。
- 合并：`literature-row-actions` 快进合回 `main` 并推送（`9944cbb`），本记录随后提交。
