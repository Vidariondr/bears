import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { thirdPartyNotices } from './scripts/third-party-notices.ts'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss(), thirdPartyNotices(import.meta.dirname)],
  build: {
    outDir: 'dist',
  },
  server: {
    proxy: {
      // Overridable so several dev servers can run side by side against different backends.
      // Host passed on unchanged (the string shorthand would rewrite it to the API's port), so
      // the backend sees the page's own origin and takes its POSTs as same-origin.
      '/api': {
        target: process.env.BEARS_DEV_API_URL ?? 'http://localhost:8000',
        changeOrigin: false,
      },
    },
  },
})
