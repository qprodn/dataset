# 数据集制作前端

浏览器界面。后端单独启动，默认 `http://127.0.0.1:8000`。

```bash
npm install
npm run dev
```

开发服务器和部署一样挂在 `/dataset/` 下，打开 `http://localhost:5173/dataset/`（访问根路径会自动跳过去）。接口只有一个入口 `/dataset/api`：前端的接口请求都发到这里，开发服务器把它代理到后端，去掉 `/dataset/api` 后转发，和线上走同一条通路。`/dataset/projects/new` 等其余地址都是页面，由开发服务器回退到入口页面。

接口文档在后端自己的地址上：`http://127.0.0.1:8000/docs`，开发服务器不转发它。
