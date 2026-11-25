import { resolve } from 'node:path'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')
  return {
    plugins: [react()],
    resolve: { alias: { '@': resolve(process.cwd(), 'src') } },
    preview: { port: 4173, proxy: { '/api': { target: env.VITE_API_PROXY || 'http://127.0.0.1:8000', changeOrigin: true } } },
    server: {
      port: 5173,
      proxy: { '/api': { target: env.VITE_API_PROXY || 'http://127.0.0.1:8000', changeOrigin: true } },
    },
  }
})
