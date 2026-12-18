import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// In development, /api calls go to the FastAPI server on port 8000.
export default defineConfig({
  plugins: [vue()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
