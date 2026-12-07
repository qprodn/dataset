# 部署

两个独立镜像、两个独立容器，由同一个 compose 文件编排：

- `backend`：FastAPI + uvicorn，只在容器网络内可见，通过 `host.docker.internal` 访问宿主机上 1Panel 管理的 pg 和 MinIO
- `web`：Caddy 托管 React 构建产物，并把接口入口 `/api`、`/health` 和接口文档（`/docs`、`/openapi.json`）转给 `backend`，对外暴露 `${WEB_PORT}`，整个站点在基础路径 `/dataset` 下

| 文件 | 作用 |
|---|---|
| `Dockerfile.backend` | 后端镜像，uv 按 `backend/uv.lock` 安装 |
| `Dockerfile.web` | 前端镜像，Node 构建后交给 Caddy |
| `Caddyfile` | 静态托管 + API 转发规则 |
| `compose.yaml` | 编排，项目名 `dataset` |
| `init-server.sh` | 初始化 pg 库、MinIO 桶和专用账号，可重复执行 |
| `.env.example` | 环境变量模板 |

## 基础路径

整个站点挂在 `/dataset` 下：页面是 `http://<主机>:${WEB_PORT}/dataset/`，健康检查是 `/dataset/health`，接口文档是 `/dataset/docs`（没有鉴权，和接口一样对外公开）。不带 `/dataset` 的地址会带着原路径跳转过去（308），旧地址和书签还能用。

接口只有一个入口 `/dataset/api/...`：前端的接口请求、外部程序（脚本、别的服务）和测试都走它，例如 `/dataset/api/projects`。去掉 `/api` 后全部转给后端，不看请求头。

`/dataset/projects/...` 只服务页面（`/dataset/projects/new`、`/dataset/projects/:id` 及其下的页面，首页在 `/dataset/`），和 Vite 开发代理一样：不转给后端，先找静态文件，找不到的回退到入口页面。用 GET 请求这个前缀下的地址，拿回的是入口页面的 HTML，不是接口数据；已有的书签不用换。

`/dataset` 和 `/api` 由 `web` 容器里的 Caddy 去掉，`backend` 的路由不带这些前缀，收到的仍是 `/projects/...`。

- 站点的基础路径写在两处，必须一致：`Caddyfile` 和前端构建时的 `frontend/vite.config.ts`（`base`）。改了要重新构建 `web` 镜像。
- 接口入口的 `/api` 也写在前端的两处，必须和 `Caddyfile` 的 `handle_path /api/*` 一致：`frontend/src/api.ts`（接口请求的地址）和 `frontend/vite.config.ts`（开发代理）。前端这边改了要重新构建 `web` 镜像。
- 接口文档要知道接口入口的路径：`compose.yaml` 里 `backend` 的 `UVICORN_ROOT_PATH`，文档页面据此引用 `/dataset/api/openapi.json`，「Try it out」发出的请求也走 `/dataset/api`。它要和 `Caddyfile` 里的接口入口一致，改了重启 `backend` 即可；后端单独部署时按它前面的路径改。

`web` 前面如果还有别的反向代理，把 `/dataset` 开头的请求原样转过来。在前一层就把前缀去掉的话，这里收到的地址不带 `/dataset`，会被跳回 `/dataset` 下，来回循环。

## 首次部署

```bash
# 本地：服务器上建目录
ssh tx1 'sudo mkdir -p /opt/dataset && sudo chown ubuntu:ubuntu /opt/dataset'

# 本地：同步代码
rsync -a --delete \
  --exclude .git --exclude node_modules --exclude .venv --exclude __pycache__ \
  --exclude .pytest_cache --exclude .ruff_cache --exclude frontend/dist --exclude prototype \
  --exclude .DS_Store --exclude .zcode --exclude .claude \
  --exclude 'deploy/.env' --exclude 'backend/.env.e2e' \
  ./ tx1:/opt/dataset/

# 服务器：写 .env、初始化、构建启动
ssh tx1
cd /opt/dataset
cp deploy/.env.example deploy/.env && chmod 600 deploy/.env
openssl rand -hex 20      # 作为 S3_SECRET_ACCESS_KEY 填进 .env
vi deploy/.env            # 再填 DATABASE_URL 的密码；国内服务器把 INDEX_URL / NPM_REGISTRY 换成镜像
bash deploy/init-server.sh
docker compose -f deploy/compose.yaml up -d --build
```

## 更新发布

```bash
# 本地（exclude 同上）
rsync -a --delete ... ./ tx1:/opt/dataset/

# 服务器
cd /opt/dataset && docker compose -f deploy/compose.yaml up -d --build
```

只重建其中一端：`docker compose -f deploy/compose.yaml up -d --build backend`（或 `web`）。

## 模型配置

模型配置（`base_url`、`api_key`、`model_name`）和当前选中的模型存在数据库里（`project.model`、`project.project.selected_model_id`），问题提示词和输出语言存在 `project.setting` 里。部署**不需要新增环境变量**，默认提示词也在代码里。

密钥是明文存库（ADR 0020），接口只写不回显；备份数据库时按敏感数据处理，不要把它放进公开日志或工单。

## 全流程测试

全流程测试的说明和配置见 `.scratch/api-e2e/spec.md`，本机配置放在 `backend/.env.e2e`（不进仓库）。在后端目录下运行：

```bash
uv run --env-file .env.e2e pytest --e2e tests/e2e
```

默认的 CRUD 全流程不调模型，只需要 `DATASET_API_URL`。真正调模型的生成用例是 opt-in：只有同时配置了 `E2E_MODEL_BASE_URL`、`E2E_MODEL_API_KEY`、`E2E_MODEL_NAME` 才跑，否则跳过。`E2E_MODEL_*` 只给全流程测试用，后端运行时不读它们，线上服务也不需要。

## 升级：清掉旧版本留下的文献（一次性）

文献现在归项目所有，不再有独立于项目的文献入口。从旧版本升级时，后端启动会检查 `literature.literature` 里有没有不属于任何项目的文献，有就拒绝启动，日志里是这一句：

```
库里还有 N 篇没有所属项目的文献，按部署说明清理后再启动。
```

启动脚本不会自动删任何数据，按下面三步手工清一次。全新的库不需要这一步。

1. 删掉旧的文献记录、它们的文献 metadata 行和原件记录。用 `psql` 连到 `DATABASE_URL` 指的库：

   ```sql
   BEGIN;
   DELETE FROM metadata.entry
    WHERE owner_type = 'literature'
      AND owner_id IN (SELECT id FROM literature.literature WHERE project_id IS NULL);
   DELETE FROM file.stored_object
    WHERE id IN (SELECT original_id FROM literature.literature WHERE project_id IS NULL);
   DELETE FROM literature.literature WHERE project_id IS NULL;
   COMMIT;
   ```

2. 清空对象存储里的原件：在 MinIO 控制台里把 `.env` 中 `S3_BUCKET` 那个桶（默认 `dataset`）下的对象全部删掉；装了 `mc` 的话是 `mc rm --recursive --force <别名>/dataset/`。桶里目前只放原件，清空不影响别的数据。

3. 重启后端：`docker compose -f deploy/compose.yaml up -d backend`。`docker compose -f deploy/compose.yaml logs backend` 里不再出现上面那句，就清理干净了。

## 日常

- 状态：`docker compose -f deploy/compose.yaml ps`
- 日志：`docker compose -f deploy/compose.yaml logs -f backend`；`web` 是 Caddy 访问日志
- 表结构由后端启动时自动创建（`backend/src/dataset_backend/schema.py`），目前没有迁移工具，改表要手工 ALTER

## 前后端分开部署

`web` 不依赖 compose 网络：把 `.env` 里的 `BACKEND_UPSTREAM` 改成后端可达地址即可，后端那边需要给 `backend` 加上 `ports`。
