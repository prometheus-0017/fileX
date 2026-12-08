import { createRequire } from 'node:module'
import { dirname } from 'node:path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// stellarwindowmanager 是 link: 进来的，真实目录在本项目之外，
// 不加进 fs.allow 的话 dev server 会拒掉它的源码请求。
const require = createRequire(import.meta.url)
const stellarRoot = dirname(require.resolve('stellarwindowmanager/package.json'))

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],

  resolve: {
    // 链接包里也装了一份 vue，统一用本项目这份，免得运行时出现两个 Vue 实例
    dedupe: ['vue'],
  },

  optimizeDeps: {
    include: ['@vue/devtools-api'],
    // 该包发的是 .ts/.vue 源码，得走插件编译，不能被 esbuild 预打包
    exclude: ['stellarwindowmanager'],
  },
  server: {
    port:15173,
    fs: {
      allow: [stellarRoot],
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:6392',
        changeOrigin: true,
      },
    },
  },
})
