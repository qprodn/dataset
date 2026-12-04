# 03: 发布到 `tx1` 并在线上核对

**What to build:** 取原件的接口发布到已部署的那一套服务上，外部程序从 `/dataset/api/...` 能取到原件。这张票会动线上：只重建后端，已有的数据不动。

**Blocked by:** 02: 取原件的接口

**Status:** done

- [x] 按部署说明把仓库同步到服务器并重建 `backend`：后端容器健康，启动日志里没有报错。同步时沿用部署说明里的排除清单，环境文件、虚拟环境、`node_modules` 这些不上服务器。
- [x] 线上的接口清单里出现取原件的接口，标题是中文。
- [x] 在「测试项目」里导入一篇原件，从 `/dataset/api/...` 取回，和导入的文件逐字节相同，三个响应头正确；取完删掉这篇文献，项目篇数回到 0。

不做：前端发布（这张票不动 `web`）、别的新功能。

## Comments

**2026-12-04 完成（发布的是 `e60e937`，集成分支变基到 `main` 之后的版本）。**

- 15:58 发布到 `tx1`（`docker compose -f deploy/compose.yaml up -d --build backend`）：同步沿用部署说明的排除清单，`web` 没有动。旧的后端镜像是 `eba0f131124e`，发布前打了标签 `dataset-backend:pre-original-download`，要回退就把它改回 `dataset-backend:local` 再 `up -d backend`。新镜像是 `1e90bc354589`。
- `backend` 重建后健康，启动日志里是 `Application startup complete`，没有报错；核对期间日志里也没有报错。
- 线上的接口清单里出现 `GET /projects/{project_id}/literature/{literature_id}/original`，标题「取原件」，归在「原始文献」，成功响应标成二进制。
- 在「测试项目」里导入一篇 3 MiB 的原件（`给水泵运行规程.pdf`），从 `/dataset/api/...` 取回：响应体和导入的逐字节相同，SHA-256 一致；`Content-Type` 是 `application/pdf`，`Content-Length` 是 `3145728`，`Content-Disposition` 带 `filename*`（解码回来是 `给水泵运行规程.pdf`）和 ASCII 退路 `_______.pdf`。文献改名之后文件名不变。删掉之后取原件是 404，项目篇数回到 0。
- 另外导入了两篇 40 KB 的原件（`.txt`、`.pdf`），分别用 `Accept-Encoding: identity` 和 `gzip` 各取了一次：两种类型带 `identity` 时都带 `Content-Length`；`.txt` 带 `gzip` 时被 Caddy 压缩，没有 `Content-Length`；`application/pdf` 不压缩，仍带 `Content-Length`。两篇都已删除，结束时「测试项目」是 0 篇。
- 这次同步顺带把服务器上的 `deploy/Caddyfile`、`deploy/README.md`、`frontend/README.md` 换成 `main` 上的版本（服务器上还是接口入口那次评审修正之前的副本）。`web` 镜像没有重建，下次重建 `web` 时会用上。
