import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  
  optimizeDeps: {
    include: ['@vue/devtools-api'],
  },
  server: {
    port:15173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:6392',
        changeOrigin: true,
      },
    },
  },
})
