# 04: 全流程测试与发布核对

**What to build:** 全流程用例 `tests/e2e/test_07_chunks.py` 照取原件那组写：导入一篇小原件、整批传块、列表和取块闭环、重传覆盖、404/422 的 detail 原文、删除文献默认连带删块（有存储配置时直查库核对行数为 0）、`keep_chunks=true` 保留（直查库核对块行还在）。`workspace` 加块的路径方法，直查存储只加 SELECT 方法。最后把后端发布到已部署的那一套服务上并在线上核对。

**Blocked by:** 03: 删除文献的可选保留参数

**Status:** done

- [x] e2e：导入→传 3 块（1 块带 metadata）→列表逐项等于上传响应→取单块等于第一项；重传 2 块后列表恰为第二批。
- [x] e2e：404（项目、文献、跨项目）与 422（空数组、空白正文）的 detail 原文正确。
- [x] e2e：默认删连带（有存储配置时直查库核对块行与块 metadata 行为 0）；`keep_chunks=true` 保留块（直查库核对块行在、source_name 正确）。
- [x] 已知代价写明：保留块用例会在测试项目的库里留下几行永久死行（保留的块本期没有清除路径），写进用例 docstring 和这里。
- [x] 发布到线上：重建 `backend`，容器健康、启动日志无报错；旧镜像先打回退标签。
- [x] 线上的接口清单出现三个中文标题的新接口（归「文本块」分组），删除文献的参数里有 `keep_chunks`。
- [x] `uv run --env-file .env.e2e pytest --e2e tests/e2e` 全绿；结束时测试项目篇数回到 baseline。

不做：前端发布、别的新功能。

## Comments

- 2026-12-05 04 完成：发布的是 `6e1e3a7`。
  - 旧镜像先打回退标签 `dataset-backend:pre-chunk-upload`（`1e90bc354589`），要回退就把它改回 `dataset-backend:local` 再 `up -d backend`。新镜像 `970fd66ff758`。
  - rsync 沿用部署说明的排除清单，`web` 没有动。`backend` 重建后健康，启动日志 `Application startup complete`，建表和 owner 扩约束在启动时完成，核对期间无报错。
  - 线上接口清单出现三个中文标题的新接口（归「文本块」分组），DELETE 文献的参数里有 `keep_chunks`。
  - `pytest --e2e tests/e2e`：82 通过、2 跳过（原有默认跳过的两个慢用例）；`test_07_chunks` 七条全过，直查存储的核对都执行了；结束时测试项目篇数回到 baseline。
  - keep_chunks=true 用例按已知代价在测试项目库里留了 2 行永久死行（1 块 + 1 行块 metadata），用例 docstring 里写明。
