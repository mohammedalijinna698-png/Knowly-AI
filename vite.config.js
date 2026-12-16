import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const apiProxyTarget = process.env.API_PROXY_TARGET || 'http://127.0.0.1:8002'

function createApiProxyConfig() {
  return {
    '/api': {
      target: apiProxyTarget,
      changeOrigin: true,
      configure(proxy) {
        proxy.on('error', (_err, _req, res) => {
          if (!res || res.headersSent) return
          res.writeHead(503, { 'Content-Type': 'application/json' })
          res.end(
            JSON.stringify({
              detail: `Unable to reach the Knowly AI FastAPI backend at ${apiProxyTarget}. Please ensure uvicorn is running.`,
              error_code: 'BACKEND_UNREACHABLE',
            })
          )
        })
      },
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: createApiProxyConfig(),
  },
  preview: {
    proxy: createApiProxyConfig(),
  },
})
