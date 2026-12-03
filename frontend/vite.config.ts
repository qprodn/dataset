import type { ProxyOptions } from "vite"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

// 页面导航（GET 且 Accept 含 text/html）交给 SPA，其余转给后端。
const pageOrApi: ProxyOptions = {
  target: "http://127.0.0.1:8000",
  bypass(req) {
    const accept = req.headers.accept ?? ""
    if (req.method === "GET" && accept.includes("text/html")) return "/index.html"
  },
}

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/literature": pageOrApi,
      "/projects": pageOrApi,
    },
  },
})
