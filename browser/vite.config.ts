import { readFile, rm } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { defineConfig, type Plugin } from 'vite'

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))

/** Libraries emit their .wasm files too, but the page loads those from public/engine. */
function dropDuplicateWasm(): Plugin {
  return {
    name: 'drop-duplicate-wasm',
    generateBundle(_options, bundle) {
      for (const file of Object.keys(bundle)) if (file.endsWith('.wasm')) delete bundle[file]
    },
  }
}

/** Links to the source code, as the licence asks. The address is in the file SOURCE_ADDRESS. */
function linkToSource(): Plugin {
  return {
    name: 'link-to-source',
    async transformIndexHtml(html) {
      const address = (await readFile(here('../SOURCE_ADDRESS'), 'utf8')).trim()
      return html.replace('<!-- source -->', address && `<a href="${address}" rel="noreferrer">Source code</a> · `)
    },
  }
}

/** The Android app runs the models itself, and has its own pages (../app). */
function dropWebOnlyFiles(folder: string): Plugin {
  return {
    name: 'drop-web-only-files',
    async closeBundle() {
      const { ort } = JSON.parse(await readFile(here('public/engine/manifest.json'), 'utf8')) as { ort: string }
      for (const path of [`engine/${ort}`, 'sw.js', 'favicon.svg', 'samples', 'licenses.txt']) await rm(`${folder}/${path}`, { recursive: true, force: true })
    },
  }
}

/** `vite build` makes the website, `vite build --mode app` the reader inside the Android app. */
export default defineConfig(({ mode }) => {
  const app = mode === 'app'
  const outDir = here(app ? 'dist-app' : 'dist')
  return {
    // Relative paths, so the site works from any folder (GitHub Pages serves it under /<repo>/)
    base: './',
    plugins: [dropDuplicateWasm(), linkToSource(), ...(app ? [dropWebOnlyFiles(outDir)] : [])],
    worker: { format: 'es' as const, plugins: () => [dropDuplicateWasm()] },
    build: {
      target: app ? 'es2022' : 'es2023',
      outDir,
      sourcemap: false,
      chunkSizeWarningLimit: 1500,
      rollupOptions: { input: here(app ? 'reader.html' : 'index.html') },
    },
  }
})
