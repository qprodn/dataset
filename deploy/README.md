# 部署

两个独立镜像、两个独立容器，由同一个 compose 文件编排：

- `backend`：FastAPI + uvicorn，只在容器网络内可见，通过 `host.docker.internal` 访问宿主机上 1Panel 管理的 pg 和 MinIO
- `web`：Caddy 托管 React 构建产物，并把 `/projects`、`/health` 转给 `backend`，对外暴露 `${WEB_PORT}`

| 文件 | 作用 |
|---|---|
| `Dockerfile.backend` | 后端镜像，uv 按 `backend/uv.lock` 安装 |
| `Dockerfile.web` | 前端镜像，Node 构建后交给 Caddy |
| `Caddyfile` | 静态托管 + API 转发规则 |
| `compose.yaml` | 编排，项目名 `dataset` |
| `init-server.sh` | 初始化 pg 库、MinIO 桶和专用账号，可重复执行 |
| `.env.example` | 环境变量模板 |

## 首次部署

```bash
# 本地：服务器上建目录
ssh tx1 'sudo mkdir -p /opt/dataset && sudo chown ubuntu:ubuntu /opt/dataset'

# 本地：同步代码
rsync -a --delete \
  --exclude .git --exclude node_modules --exclude .venv --exclude __pycache__ \
  --exclude .pytest_cache --exclude .ruff_cache --exclude frontend/dist --exclude prototype \
  --exclude .DS_Store --exclude 'deploy/.env' \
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
