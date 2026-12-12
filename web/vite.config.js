import { defineConfig } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'

// dev: run `python -m dotstage --data data run --backend preview` with web_port 8765 next to `npm run dev`
const backend = process.env.DOTSTAGE_BACKEND || 'http://127.0.0.1:8765'

export default defineConfig({
  plugins: [svelte()],
  build: { outDir: '../src/dotstage/web/dist', emptyOutDir: true },
  // fs.allow: the help pages import ../docs/**/*.md (lib/docs.js)
  server: { proxy: { '/api': { target: backend, ws: true } }, fs: { allow: ['.', '../docs'] } },
})
