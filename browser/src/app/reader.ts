/** Reads the score the app has ready, tells the app how far it is, and hands over the result. */

import type { FromWorker, Manifest, ToPython } from '../engine/protocol'
import { call } from './native'

const engine = new URL('engine/', document.baseURI).href

// Calls wait for the one before, so that the app gets them in order
let last: Promise<unknown> = Promise.resolve()
const inOrder = (...options: Parameters<typeof call>) => (last = last.then(() => call(...options)))

const fail = (error: unknown) => void call('failed', { message: error instanceof Error ? error.message : String(error) })

async function main(): Promise<void> {
  const manifest = (await (await fetch(`${engine}manifest.json`)).json()) as Manifest
  const python = new Worker(new URL('../engine/python.worker.ts', import.meta.url), { type: 'module' })
  const tell = (message: ToPython, transfer: Transferable[] = []) => python.postMessage(message, transfer)
  python.onerror = (event) => fail(event.message || 'A background process stopped unexpectedly.')
  python.onmessage = async ({ data }: MessageEvent<FromWorker>) => {
    try {
      await answer(data)
    } catch (error) {
      fail(error)
    }
  }

  async function answer(message: FromWorker): Promise<void> {
    if (message.type === 'failed') return fail(message.message)
    if (message.type === 'progress') {
      const { stage, done, total } = message
      return void (await inOrder('progress', { stage, done, total }))
    }
    if (message.type === 'ready') {
      const { name } = (await (await call('job')).json()) as { name: string }
      const bytes = await (await call('source')).arrayBuffer()
      return tell({ type: 'transcribe', name, bytes }, [bytes])
    }
    const { musicxml, pages, musicPages, skippedPages } = message.result
    for (const [i, page] of pages.entries()) await inOrder('put-page', { number: i + 1 }, new Uint8Array(await page.arrayBuffer()))
    const details = { ...message.details, 'Python memory': `${Math.round(message.pythonMemory / 1e6)} MB` }
    await inOrder('finish', { pages: pages.length, musicPages, skippedPages, details }, new TextEncoder().encode(musicxml))
  }

  tell({ type: 'start', engine, manifest, models: null })
}

main().catch(fail)
