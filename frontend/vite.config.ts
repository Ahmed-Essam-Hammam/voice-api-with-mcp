import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development, keep the frontend on Vite while forwarding API and WebSocket
// traffic to the local FastAPI server. In production, Caddy serves both origins.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/v1': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        ws: true,
      },
      '/health': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
