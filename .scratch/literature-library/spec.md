# 文献库与 file 模块

这一轮实现 file 支撑模块，以及包在它上面的文献库。文献的应用服务调用 file 的应用服务。file 不知道文献，也不提供 HTTP。

## file

保存不透明字节。PostgreSQL 只存元数据：标识、原始文件名、媒体类型、字节数、SHA-256、存储键、创建时间。存储键就是标识。端口是放入、读取、删除。删除时先删字节，再删元数据。对象已经不在，删除仍算成功。file 不检查扩展名。

一个进程只用一种字节存储，由 `OBJECT_STORE` 选择，默认 `local`。`local` 写到 `FILE_STORAGE_ROOT`，默认 `data/objects`。`s3` 用 S3 兼容接口，必填 `S3_ENDPOINT_URL`、`S3_BUCKET`、`S3_ACCESS_KEY_ID`、`S3_SECRET_ACCESS_KEY`。`S3_REGION` 默认 `us-east-1`，`S3_ADDRESSING_STYLE` 默认 `path`。程序不创建桶。不按对象混用两种存储，也不迁移已有字节。

## 文献

一篇文献有标识、名称、metadata、原件标识。名称必填，去掉首尾空白，可以重复。metadata 是这篇文献自己的 JSON 对象，键和值都是字符串，可以是空对象。没有文献正文，没有文献标签。

入库必须带一份原件。一篇文献恰好一份，这一轮不能更换，不与别的文献共用。接受的扩展名是 pdf、doc、docx、txt、md、json、jsonl，大小写不敏感。类型限制在文献的入库用例里。json 和 jsonl 整份保存，不把里面的字段读成 metadata。

文献表只存原件标识，不建指向 file 的外键。删除文献时先删文献记录，再删原件。

## HTTP

- `POST /literature`：multipart，字段 `name`、`metadata`（JSON 字符串，省略则是空对象）、文件字段 `original`
- `GET /literature`：按创建时间从新到旧
- `GET /literature/{id}`
- `PATCH /literature/{id}`：可以改名称和整份 metadata
- `DELETE /literature/{id}`

详情返回标识、名称、metadata、原件标识和创建、更新时间。不返回字节，也没有下载地址。非法名称、metadata 或原件类型返回 422。找不到文献返回 404。

## 不做

解析、文献正文、文献标签、更换原件、预训练导出、项目引用、切块、前端、预签名下载。数据库连接用 `DATABASE_URL`，默认 `postgresql://localhost/dataset`。服务启动时创建两张表。
