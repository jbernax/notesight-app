/** Page-side handle on the transcription engine: downloads it, starts it, and runs one score at a time. */

import { discard } from './memory'
import type { FromWorker, Manifest, Stage, ToModels, ToPython, Transcription } from './protocol'

const base = new URL('engine/', document.baseURI).href

export interface Progress {
  stage: Stage | 'downloading' | 'starting'
  done: number
  total: number
}

export interface Outcome extends Transcription {
  seconds: { start: number; transcribe: number }
  pythonMemory: number
  threads: number
}

export class Cancelled extends Error {}

let manifest: Manifest | null = null

async function loadManifest(): Promise<Manifest> {
  if (!manifest) {
    const response = await fetch(`${base}manifest.json`)
    if (!response.ok) throw new Error('The transcription engine is missing from this site.')
    manifest = (await response.json()) as Manifest
    navigator.serviceWorker.controller?.postMessage({ type: 'keep', files: Object.keys(manifest.files) })
  }
  return manifest
}

/** Bytes still to be downloaded before a score can be read; 0 once the browser has everything. */
export async function missingBytes(): Promise<number> {
  const { files } = await loadManifest()
  const missing = await Promise.all(
    Object.entries(files).map(async ([file, bytes]) => ((await caches.match(base + file)) ? 0 : bytes)),
  )
  return missing.reduce((sum, bytes) => sum + bytes, 0)
}

// Waits between attempts, in milliseconds. A phone moving from Wi-Fi to mobile data drops every
// connection at once, and is usually back within a few seconds.
const RETRY_AFTER = [500, 2000, 5000]

export class Interrupted extends Error {}

async function download(signal: AbortSignal, onProgress: (progress: Progress) => void): Promise<void> {
  const { files } = await loadManifest()
  const missing: string[] = []
  for (const file of Object.keys(files)) if (!(await caches.match(base + file))) missing.push(file)
  const total = missing.reduce((sum, file) => sum + files[file], 0)
  const received = new Map<string, number>()

  // Reading each file to the end is enough: the service worker stores it on the way through
  const read = async (file: string) => {
    const response = await fetch(base + file, { signal })
    if (!response.ok || !response.body) throw new Error(`Could not download ${file} (${response.status}).`)
    const reader = response.body.getReader()
    let bytes = 0
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return
      received.set(file, (bytes += value.byteLength))
      discard(value)
      onProgress({ stage: 'downloading', done: [...received.values()].reduce((sum, n) => sum + n, 0), total })
    }
  }
  const persist = async (file: string) => {
    for (const wait of RETRY_AFTER) {
      try {
        return await read(file)
      } catch {
        signal.throwIfAborted()
        await new Promise((resolve) => setTimeout(resolve, wait))
      }
    }
    await read(file).catch(() => {
      throw new Interrupted()
    })
  }
  await Promise.all(missing.map(persist))
}

export class Engine {
  readonly threads = Math.max(1, Math.min(4, navigator.hardwareConcurrency || 1))
  private python: Worker | null = null
  private models: Worker | null = null
  private ready: Promise<void> | null = null
  private listener: ((message: FromWorker) => void) | null = null
  private abort: (() => void) | null = null

  async transcribe(name: string, bytes: ArrayBuffer, onProgress: (progress: Progress) => void): Promise<Outcome> {
    const cancelled = new Promise<never>((_, reject) => {
      this.abort = () => reject(new Cancelled())
    })
    cancelled.catch(() => {})
    const downloads = new AbortController()
    try {
      const started = performance.now()
      if (!this.ready) {
        await Promise.race([download(downloads.signal, onProgress), cancelled])
        onProgress({ stage: 'starting', done: 0, total: 0 })
        this.ready = this.start()
      }
      await Promise.race([this.ready, cancelled])
      const running = performance.now()
      const outcome = await Promise.race([this.run(name, bytes, onProgress), cancelled])
      return {
        ...outcome.result,
        pythonMemory: outcome.pythonMemory,
        threads: this.threads,
        seconds: { start: (running - started) / 1000, transcribe: (performance.now() - running) / 1000 },
      }
    } catch (error) {
      downloads.abort()
      // A worker that failed or was interrupted may hold a lot of memory: start afresh next time
      this.stop()
      throw error
    } finally {
      this.abort = null
    }
  }

  cancel(): void {
    this.abort?.()
  }

  private stop(): void {
    this.python?.terminate()
    this.models?.terminate()
    this.python = this.models = this.ready = this.listener = null
  }

  private async start(): Promise<void> {
    const engineManifest = await loadManifest()
    this.python = new Worker(new URL('./python.worker.ts', import.meta.url), { type: 'module' })
    this.models = new Worker(new URL('./models.worker.ts', import.meta.url), { type: 'module' })
    const { port1, port2 } = new MessageChannel()
    const crashed = (event: ErrorEvent) =>
      this.listener?.({ type: 'failed', message: event.message || 'A background process stopped unexpectedly.' })
    this.python.onerror = this.models.onerror = crashed
    this.python.onmessage = ({ data }: MessageEvent<FromWorker>) => this.listener?.(data)

    const forModels: ToModels = { type: 'start', engine: base, manifest: engineManifest, threads: this.threads, python: port1 }
    this.models.postMessage(forModels, [port1])
    await this.request({ type: 'start', engine: base, manifest: engineManifest, models: port2 }, [port2], 'ready')
  }

  private run(name: string, bytes: ArrayBuffer, onProgress: (progress: Progress) => void) {
    return this.request({ type: 'transcribe', name, bytes }, [bytes], 'done', onProgress)
  }

  private request<T extends 'ready' | 'done'>(
    message: ToPython,
    transfer: Transferable[],
    answer: T,
    onProgress?: (progress: Progress) => void,
  ): Promise<Extract<FromWorker, { type: T }>> {
    return new Promise((resolve, reject) => {
      this.listener = (reply) => {
        if (reply.type === 'progress') onProgress?.(reply)
        else if (reply.type === 'failed') reject(new Error(reply.message))
        else if (reply.type === answer) resolve(reply as Extract<FromWorker, { type: T }>)
      }
      this.python!.postMessage(message, transfer)
    })
  }
}
