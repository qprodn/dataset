# 01: 文献详情页的「下载原件」

**What to build:** 文献详情页右上角的操作区加一个「下载原件」链接。点它直接走已有的取原件接口，由浏览器按响应头保存成导入时的原始文件名。只加这一个入口，不碰文本块。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] `frontend/src/api.ts` 导出拼接口地址的函数 `apiUrl(path)`，返回 `BASE_PATH + "/api" + path`；`BASE_PATH` 仍只定义一次，现有的 `request` 也改用它。
- [x] 文献详情页页头操作区的顺序是「返回文献」「下载原件」「删除」。
- [x] 「下载原件」是普通 `<a>`（`className="btn"`），`href` 指向 `/projects/{project_id}/literature/{literature_id}/original`。
- [x] 点击后浏览器保存一份文件，文件名是导入时的原始文件名（含中文时正确）；不经过前端 `fetch`，不解析 `Content-Disposition`。
- [x] 文献列表页不加下载按钮。
- [x] 404/500 不做页内错误提示，由浏览器显示接口返回的 JSON（已接受）。
- [x] `npm run build` 和 `npm run lint` 通过。

不做：文本块区域、文本块下载、后端改动、发布。

## Comments

- 2026-12-05 01 完成：`5e5a9c2`（合并 `7d70803`、`5f4a1c0`）。`npm run build`、`npm run lint` 通过。评审修正 `09d25f5`（取原件地址改用 `literatureOriginalUrl`）。本地验收见 03。
