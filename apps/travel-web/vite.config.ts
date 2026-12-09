import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

const proxy = {
  '/api/travel-agent': 'http://127.0.0.1:8788',
  '/api': 'http://127.0.0.1:8787',
}

export default defineConfig({
  plugins: [tailwindcss()],
  server: { proxy },
  preview: { proxy },
  build: {
    rollupOptions: {
      output: { manualChunks: { react: ['react', 'react/jsx-runtime', 'react-dom/client'] } },
    },
  },
})
