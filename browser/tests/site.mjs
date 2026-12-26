/** Serves dist/ the way a static host does (no special headers) and drives it with a real browser. */

import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import playwright from 'playwright'
import { preview } from 'vite'

export async function serve() {
  const root = fileURLToPath(new URL('..', import.meta.url))
  const faults = { pattern: null, left: 0 }
  const cutConnections = {
    name: 'cut-connections',
    configurePreviewServer: ({ middlewares }) => {
      middlewares.use((request, _response, next) => {
        if (faults.left > 0 && faults.pattern.test(request.url)) {
          faults.left--
          request.socket.destroy()
        } else next()
      })
    },
  }
  const server = await preview({
    root,
    configFile: false,
    plugins: [cutConnections],
    preview: { port: 0, host: '127.0.0.1' },
    logLevel: 'error',
  })
  const { port } = server.httpServer.address()
  return {
    // localhost counts as a secure address, which service workers need
    url: `http://localhost:${port}/`,
    faults,
    close: () => server.close(),
  }
}

export async function open(browserName, url, device = {}) {
  const browser = await playwright[browserName].launch()
  const context = await browser.newContext({ ...device, serviceWorkers: 'allow' })
  const requests = []
  context.on('request', (request) => requests.push({ method: request.method(), url: request.url() }))
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => message.type() === 'error' && errors.push(message.text()))
  await page.goto(url)
  await page.locator('#choose:visible, #problem:visible').first().waitFor({ timeout: 30_000 })
  return { browser, context, page, requests, errors }
}

/** Reads a score and returns its MusicXML, taken from the download button like a visitor would. */
export async function transcribe(page, file, timeout = 240_000) {
  await page.setInputFiles('#file', file)
  await page.locator('#result:visible, #problem:visible').first().waitFor({ timeout })
  if (await page.locator('#problem').isVisible()) throw new Error(await page.locator('#problem').textContent())
  const [download] = await Promise.all([page.waitForEvent('download'), page.click('#save')])
  return { musicxml: await readFile(await download.path(), 'utf8'), name: download.suggestedFilename() }
}

export async function details(page) {
  return page.locator('#details').evaluate((list) =>
    Object.fromEntries([...list.querySelectorAll('dt')].map((dt) => [dt.textContent, dt.nextElementSibling.textContent])),
  )
}
