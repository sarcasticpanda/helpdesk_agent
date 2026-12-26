import path from "node:path"
import { fileURLToPath } from "node:url"

import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const here = path.dirname(fileURLToPath(import.meta.url))

// The portal is built into the Python app's static folder and committed, so running the app, Docker and the
// release zip never need Node. FastAPI reads manifest.json to link the hashed files (app/portal.py).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/static/portal/",
  resolve: { alias: { "@": path.resolve(here, "src") } },
  build: {
    outDir: path.resolve(here, "../app/static/portal"),
    emptyOutDir: true,
    manifest: "manifest.json",
    // No inline polyfill and no data: URLs: the site's CSP is default-src 'self'.
    modulePreload: { polyfill: false },
    assetsInlineLimit: 0,
    target: "es2022",
    sourcemap: false,
    rollupOptions: { input: path.resolve(here, "src/main.tsx") },
  },
})
