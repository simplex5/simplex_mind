import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The Python server serves /rooms/** and /sprites/** straight from public/ and
// everything else from dist/, so the build does not copy public/ into dist/.
// `npm run dev` serves the page on 3335 and forwards the event stream to the
// Python server on 3333. changeOrigin must stay true: the server refuses any
// Host header but its own, and without it the proxy would pass on localhost:3335.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    copyPublicDir: false,
    // Never inline assets as data: URIs — every font stays a same-origin file
    assetsInlineLimit: 0,
  },
  server: {
    port: 3335,
    strictPort: true,
    proxy: {
      '/events': {
        target: 'http://127.0.0.1:3333',
        changeOrigin: true,
      },
    },
  },
})
