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
      '/api': process.env.BEARS_DEV_API_URL ?? 'http://localhost:8000',
    },
  },
})
