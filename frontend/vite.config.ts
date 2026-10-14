import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The frontend only ever calls relative /api/ paths — no host, no port — so one
// build runs in every environment with nothing environment-specific baked in.
//
// In production nginx strips the /api prefix before forwarding: the browser asks
// for /api/identity/me and the backend receives /identity/me. The rewrite below
// reproduces that locally. Without it the backend would see /api/identity/me in
// dev and /identity/me in production, and only one of them would work.
//
// 127.0.0.1 rather than localhost deliberately: uvicorn binds IPv4 only
// (--host 0.0.0.0), while Node may resolve localhost to ::1 first and return a
// connection refused that looks like the backend is down when it isn't.
const BACKEND = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': {
        target: BACKEND,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})