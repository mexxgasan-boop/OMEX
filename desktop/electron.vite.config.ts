import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'electron-vite'

const { version } = JSON.parse(readFileSync(resolve('package.json'), 'utf8')) as { version: string }

export default defineConfig({
  main: {},
  preload: {
    build: {
      // Preload в песочнице не умеет импортировать ES-модули: нужен один файл CommonJS.
      rolldownOptions: { output: { format: 'cjs', entryFileNames: 'index.cjs' } },
    },
  },
  renderer: {
    plugins: [react(), tailwindcss()],
    define: { __APP_VERSION__: JSON.stringify(version) },
    // Файлы читаются с диска, дробить их ради скорости загрузки незачем.
    build: { minify: true, chunkSizeWarningLimit: 2000, license: { fileName: 'licenses.md' } },
  },
})
