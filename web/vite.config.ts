import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// `npm run dev` shows the screens with live reload. Run `python -m tools.dev` beside it.
const app = 'http://127.0.0.1:8318'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': { target: app, changeOrigin: true, headers: { origin: app, 'x-app-token': 'dev' } },
    },
  },
  test: { environment: 'jsdom', setupFiles: './src/test/setup.ts', globals: true },
})
