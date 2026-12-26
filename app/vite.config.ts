import { readFileSync } from 'node:fs'
import vue from '@vitejs/plugin-vue'
import { defineConfig, type Plugin } from 'vite'

/** Names the software in these pages after that of the reader. */
function licences(): Plugin {
  return {
    name: 'licences',
    generateBundle() {
      const packages = new Set([...this.getModuleIds()].flatMap((id) => /node_modules\/((?:@[^/]+\/)?[^/]+)\//.exec(id)?.[1] ?? []))
      const lines = [...packages].sort().map((name) => {
        const { license, homepage = '' } = JSON.parse(readFileSync(`node_modules/${name}/package.json`, 'utf8'))
        return `${name.padEnd(24)} ${String(license).padEnd(15)} ${homepage}`.trimEnd()
      })
      const reader = readFileSync('../browser/public/licenses.txt', 'utf8').trimEnd()
      const fonts = `${'Liberation Serif'.padEnd(24)} ${'OFL-1.1'.padEnd(15)} https://github.com/liberationfonts/liberation-fonts`
      this.emitFile({ type: 'asset', fileName: 'licenses.txt', source: [reader, ...lines, fonts, '', readFileSync('src/device/fonts/LICENSE', 'utf8')].join('\n') })
    },
  }
}

export default defineConfig({
  define: { __SOURCE_ADDRESS__: JSON.stringify(readFileSync('../SOURCE_ADDRESS', 'utf8').trim()) },
  plugins: [vue(), licences()],
  build: { target: 'es2022', rollupOptions: { input: 'app.html' } },
})
