import type { ProxyOptions } from "vite"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

// 站点的基础路径，开发和构建都按它来，和部署的 Caddyfile 必须一致。
const BASE_PATH = "/dataset"

// 页面导航（GET 且 Accept 含 text/html）交给 SPA，其余转给后端。
// 后端不认识基础路径，转过去之前去掉前缀。
const pageOrApi: ProxyOptions = {
  target: "http://127.0.0.1:8000",
  bypass(req) {
    const accept = req.headers.accept ?? ""
    // 原样放行：后面 Vite 自己去掉前缀，再回退到 index.html
    if (req.method === "GET" && accept.includes("text/html")) return req.url
  },
  rewrite: (path) => path.slice(BASE_PATH.length),
}

export default defineConfig({
  base: `${BASE_PATH}/`,
  plugins: [react()],
  server: {
    proxy: {
      [`${BASE_PATH}/projects`]: pageOrApi,
    },
  },
})
