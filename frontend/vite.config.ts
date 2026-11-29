import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/literature": {
        target: "http://127.0.0.1:8000",
        bypass(req) {
          const accept = req.headers.accept ?? ""
          if (req.method === "GET" && accept.includes("text/html")) return "/index.html"
        },
      },
    },
  },
})
