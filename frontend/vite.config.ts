import type { ProxyOptions } from "vite"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

// 站点的基础路径，开发和构建都按它来，和部署的 Caddyfile 必须一致。
const BASE_PATH = "/dataset"

// 接口入口，基础路径下的 /api，和部署的 Caddyfile 必须一致。
const API_ENTRY = `${BASE_PATH}/api`

// 接口入口：/dataset/api 下的请求转给本机后端，和线上的 Caddy 走同一条通路。
// 后端不认识 /dataset/api，转过去之前去掉。
const api: ProxyOptions = {
  target: "http://127.0.0.1:8000",
  rewrite: (path) => path.slice(API_ENTRY.length),
}

export default defineConfig({
  base: `${BASE_PATH}/`,
  plugins: [react()],
  server: {
    proxy: {
      [API_ENTRY]: api,
    },
  },
})
