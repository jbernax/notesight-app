/** Runs the transcription pipeline (Python) and lends it the models worker and the PDF reader. */

import { NativeModels } from '../app/models'
import { Pdf } from './pdf'
import type { Feed, FromWorker, Manifest, ModelCall, ModelsLink, RawTensor, Stage, TensorInfo, ToPython, Transcription } from './protocol'
import { SharedModels } from './shared'

interface Pyodide {
  loadPackage(names: string[], options: { messageCallback(message: string): void }): Promise<void>
  registerJsModule(name: string, module: object): void
  unpackArchive(archive: ArrayBuffer, format: string, options: { extractDir: string }): void
  pyimport(name: string): { transcribe(name: string): string; clear(): void }
  runPython(code: string): void
  FS: { mkdirTree(path: string): void; writeFile(path: string, data: Uint8Array): void; readFile(path: string): Uint8Array<ArrayBuffer> }
  _module: { HEAPU8: Uint8Array }
}

const tell = (message: FromWorker) => self.postMessage(message)

let engine = ''
let manifest: Manifest
let link: ModelsLink
let pyodide: Pyodide
let entry: ReturnType<Pyodide['pyimport']>
let pdf: Pdf | null = null

const known = new Map<number, TensorInfo>()
const ask = (call: ModelCall, transfer?: Transferable[]) => link.ask(call, transfer)

const host = {
  open(model: string, released: number[]): unknown {
    for (const id of released) known.delete(id)
    return ask({ op: 'open', model, released })
  },
  close: (session: number) => void ask({ op: 'close', session }),
  tensor: (dtype: string, bytes: Uint8Array<ArrayBuffer>, dims: number[]): RawTensor => ({ dtype, bytes, dims }),
  run(session: number, names: string[], feeds: Feed[], outputs: string[], released: number[]): number[] {
    const owned = feeds.flatMap((feed) => (typeof feed === 'number' ? [] : [feed.bytes.buffer]))
    const results = ask({ op: 'run', session, names, feeds, outputs, released }, owned) as TensorInfo[]
    for (const id of released) known.delete(id)
    for (const info of results) known.set(info.id, info)
    return results.map((info) => info.id)
  },
  read(tensor: number) {
    const { dtype, dims, data } = known.get(tensor)!
    return { data: data ?? ask({ op: 'read', tensor }), dtype, dims }
  },
  progress: (stage: Stage, done: number, total: number) => tell({ type: 'progress', stage, done, total }),
  get pdf() {
    return pdf
  },
  startDrawing(file: Uint8Array<ArrayBuffer>): void {
    const pdfium = `${engine}${manifest.pdfium}/pdfium.wasm`
    ask({ op: 'draw', request: { op: 'open', pdfium, file } }, [file.buffer])
  },
  drawPage: (page: number, width: number, height: number) => void ask({ op: 'draw', request: { op: 'page', page, width, height } }),
  drawnRows: (from: number, to: number) => ask({ op: 'draw', request: { op: 'rows', from, to } }),
  stopDrawing: () => void ask({ op: 'stop drawing' }),
}

async function start(message: Extract<ToPython, { type: 'start' }>): Promise<void> {
  ;({ engine, manifest } = message)
  link = message.models ? new SharedModels(message.models) : new NativeModels(engine, manifest)
  const url = `${engine}${manifest.pyodide}/`
  const { loadPyodide } = (await import(/* @vite-ignore */ `${url}pyodide.mjs`)) as {
    loadPyodide(options: object): Promise<Pyodide>
  }
  const quiet = () => {}
  const [bundle] = await Promise.all([
    fetch(engine + manifest.python).then((r) => r.arrayBuffer()),
    loadPyodide({ indexURL: url, stdout: quiet, stderr: quiet }).then(async (loaded) => {
      pyodide = loaded
      await pyodide.loadPackage(manifest.pyodidePackages, { messageCallback: quiet })
    }),
    link.connect(),
  ])
  pyodide.unpackArchive(bundle, 'zip', { extractDir: '/notesight' })
  pyodide.registerJsModule('notesight_host', host)
  pyodide.runPython('import sys; sys.path.insert(0, "/notesight")')
  entry = pyodide.pyimport('browser_entry')
  tell({ type: 'ready' })
}

async function transcribe(name: string, bytes: ArrayBuffer): Promise<void> {
  const isPdf = name.endsWith('.pdf')
  if (isPdf) pdf ??= await Pdf.load(`${engine}${manifest.pdfium}/pdfium.wasm`)
  await link.prepare(isPdf)
  entry.clear()
  try {
    pyodide.FS.writeFile(`/work/${name}`, new Uint8Array(bytes))
    const summary = JSON.parse(entry.transcribe(name)) as Omit<Transcription, 'pages'> & { pages: string[] }
    const pages = summary.pages.map((path) => new Blob([pyodide.FS.readFile(path)], { type: 'image/png' }))
    tell({ type: 'done', result: { ...summary, pages }, pythonMemory: pyodide._module.HEAPU8.length, details: link.details() })
  } finally {
    entry.clear()
  }
}

self.onmessage = async ({ data }: MessageEvent<ToPython>) => {
  try {
    if (data.type === 'start') await start(data)
    else await transcribe(data.name, data.bytes)
  } catch (error) {
    tell({ type: 'failed', message: error instanceof Error ? error.message : String(error) })
  }
}
