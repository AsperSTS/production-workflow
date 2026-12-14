import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// La API corre aparte (uvicorn en :8000). Vite le reenvía /api para que el
// navegador vea un solo origen, igual que en producción, donde FastAPI sirve
// también este frontend ya compilado. Así la cookie de sesión y la política de
// seguridad se comportan igual en las dos.
const api = { '/api': { target: 'http://127.0.0.1:8000' } }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: api },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy: api },
  build: { target: 'es2022', sourcemap: false },
})
