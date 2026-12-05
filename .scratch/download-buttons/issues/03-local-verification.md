# 03: 本地验收两个下载入口

**What to build:** 用一套本地临时环境验收 01、02：临时后端、临时前端、无头 Chrome 检查页面，再人工点一遍下载。不发布、不重建 `web` 镜像、不碰线上数据。

**Blocked by:** 01, 02

**Status:** done

- [x] 用 `tinypg` + 本地磁盘对象存储起一个临时后端（脚本放 `/tmp`，不进仓库），建表方式和现有测试夹具一致。
- [x] 用 HTTP 建一个项目、导入一篇 `.txt` 原始文献、上传两块文本块（一块带文本块 metadata，一块不带）。
- [x] 如需要先 `cd frontend && npm install`；`npm run build`、`npm run lint` 通过。
- [x] `npm run dev`，用无头 Chrome `--dump-dom` 打开文献详情页，确认页面里有「下载原件」、两个「下载」按钮，取原件的 `href` 指向 `/dataset/api/projects/{项目}/literature/{文献}/original`。
- [x] 人在浏览器里点「下载原件」：文件名是导入时的原始文件名，内容正确。
- [x] 人在浏览器里点两块各自的「下载」：文件名是 `{source_name}-{chunk_id}.txt`，内容和上传的正文逐字符相同。
- [x] 结束后关掉临时后端和开发服务器，删掉临时数据和 `/tmp` 脚本。
- [x] 不重建 `web` 镜像，不发布到 `tx1`。

不做：发布、线上核对、把浏览器自动化测试放进仓库。

## Comments

- 2026-12-05 03 完成：在最终代码 `09d25f5` 上重跑。临时后端用 `tinypg` + 本地磁盘对象存储，导入一篇 `.txt`、上传两块文本块；`npm run build`、`npm run lint` 通过；无头 Chrome `--dump-dom` 确认「下载原件」和两个「下载」，取原件的 `href` 指向 `/dataset/api/projects/{项目}/literature/{文献}/original`；CDP 实际点了三个下载，文件名和内容逐字节一致。人在浏览器里点过一遍，没有问题。验收结束后关掉临时后端和 dev server，删掉 `/tmp/dataset-ticket03`，没有发布。
