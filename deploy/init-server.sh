#!/usr/bin/env bash
# 在服务器上初始化 dataset 需要的数据库和对象存储。可重复执行。
#
#   cd /opt/dataset && bash deploy/init-server.sh
#
# 前提：deploy/.env 已填写；pg 与 MinIO 由 1Panel 的 Docker 容器提供（容器名可用环境变量覆盖）。
set -euo pipefail

cd "$(dirname "$0")"

PG_CONTAINER="${PG_CONTAINER:-1Panel-postgresql-80PY}"
MINIO_CONTAINER="${MINIO_CONTAINER:-1Panel-minio-wnyv}"
MINIO_ENDPOINT="${MINIO_ENDPOINT:-http://127.0.0.1:9010}"
MC_IMAGE="${MC_IMAGE:-minio/mc:latest}"

[[ -f .env ]] || { echo "缺少 deploy/.env，请先 cp deploy/.env.example deploy/.env 并填写" >&2; exit 1; }

# 读 .env 里的一个值（去掉可选的成对引号）
env_value() {
    sed -n "s/^$1=//p" .env | head -1 | sed -E 's/^"(.*)"$/\1/' | sed -E "s/^'(.*)'$/\1/"
}

DATABASE_URL="$(env_value DATABASE_URL)"
S3_BUCKET="$(env_value S3_BUCKET)"
S3_ACCESS_KEY_ID="$(env_value S3_ACCESS_KEY_ID)"
S3_SECRET_ACCESS_KEY="$(env_value S3_SECRET_ACCESS_KEY)"
[[ -n "$S3_SECRET_ACCESS_KEY" ]] || { echo "请先在 .env 里填写 S3_SECRET_ACCESS_KEY（openssl rand -hex 20）" >&2; exit 1; }

# URL 末段是库名（去掉可能的查询参数）；:// 之后到 : 或 @ 之间是用户
DB_NAME="${DATABASE_URL##*/}"
DB_NAME="${DB_NAME%%\?*}"
DB_USER="$(sed -E 's#^[a-z+]+://([^:/@]+).*#\1#' <<<"$DATABASE_URL")"

echo "==> PostgreSQL：数据库 $DB_NAME（owner $DB_USER）"
PG_ADMIN="$(docker exec "$PG_CONTAINER" printenv POSTGRES_USER)"
if [[ "$(docker exec "$PG_CONTAINER" psql -U "$PG_ADMIN" -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = '$DB_NAME'")" == "1" ]]; then
    echo "    已存在，跳过"
else
    docker exec "$PG_CONTAINER" psql -U "$PG_ADMIN" -d postgres -c "CREATE DATABASE \"$DB_NAME\" OWNER \"$DB_USER\""
fi

echo "==> MinIO：桶 $S3_BUCKET，账号 $S3_ACCESS_KEY_ID（仅对该桶读写）"
# root 凭据只从 MinIO 容器的环境变量读进本进程，不打印、不落盘
urlenc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.stdin.read().strip(), safe=""))'; }
export MC_HOST_local="http://$(docker exec "$MINIO_CONTAINER" printenv MINIO_ROOT_USER | urlenc):$(docker exec "$MINIO_CONTAINER" printenv MINIO_ROOT_PASSWORD | urlenc)@${MINIO_ENDPOINT#http://}"

policy_file="$(mktemp)"
trap 'rm -f "$policy_file"' EXIT
cat >"$policy_file" <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow", "Action": ["s3:ListBucket", "s3:GetBucketLocation"], "Resource": ["arn:aws:s3:::${S3_BUCKET}"]},
    {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], "Resource": ["arn:aws:s3:::${S3_BUCKET}/*"]}
  ]
}
EOF

mc() { docker run --rm --network host -e MC_HOST_local -v "$policy_file:/tmp/policy.json:ro" "$MC_IMAGE" "$@"; }

mc mb --ignore-existing "local/$S3_BUCKET"
mc admin user add local "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY"
# 旧版 mc 策略已存在时 create 会报错，set 是覆盖写
mc admin policy create local dataset-app /tmp/policy.json 2>/dev/null || mc admin policy set local dataset-app /tmp/policy.json
mc admin policy attach local dataset-app --user "$S3_ACCESS_KEY_ID"

echo "==> 桶内容："
mc ls "local/$S3_BUCKET"
echo "==> 账号："
mc admin user info local "$S3_ACCESS_KEY_ID"
