/** Messages between the page, its workers and, in the Android app, the app. */

export interface Manifest {
  pyodide: string
  ort: string
  pdfium: string
  pyodidePackages: string[]
  python: string
  models: Record<string, { file: string; bytes: number; metadata: Record<string, string> }>
  files: Record<string, number>
}

export type Stage = 'opening' | 'staves' | 'reading' | 'page' | 'text'

export interface Transcription {
  musicxml: string
  pages: Blob[]
  musicPages: number
  skippedPages: number[]
}

export type FromWorker =
  | { type: 'ready' }
  | { type: 'progress'; stage: Stage; done: number; total: number }
  | { type: 'done'; result: Transcription; pythonMemory: number; details: Record<string, string> }
  | { type: 'failed'; message: string }

export type ToPython =
  // Without a port to the models worker, the Android app runs the models
  | { type: 'start'; engine: string; manifest: Manifest; models: MessagePort | null }
  | { type: 'transcribe'; name: string; bytes: ArrayBuffer }

export type ToModels = { type: 'start'; engine: string; manifest: Manifest; threads: number; python: MessagePort }

/** A tensor on its way to the models worker: raw bytes, whatever the number type. */
export interface RawTensor {
  dtype: string
  dims: number[]
  bytes: Uint8Array<ArrayBuffer>
}

export type Feed = RawTensor | number

/** Calls Python makes to the models worker. A number stands for a tensor that already lives there. */
export type ModelCall =
  | { op: 'hello' }
  | { op: 'open'; model: string; released: number[] }
  | { op: 'run'; session: number; names: string[]; feeds: Feed[]; outputs: string[]; released: number[] }
  | { op: 'read'; tensor: number }
  | { op: 'close'; session: number }
  | { op: 'draw'; request: Drawing }
  | { op: 'stop drawing' }

export interface TensorInfo {
  id: number
  dtype: string
  dims: number[]
  /** The numbers, if they came along with the answer. */
  data?: Uint8Array<ArrayBuffer>
}

/** How the Python worker reaches the models: `ask` returns when the answer is there. */
export interface ModelsLink {
  connect(): Promise<void>
  /** Called before each score, while it is still possible to wait for something. */
  prepare(isPdf: boolean): Promise<void>
  ask(call: ModelCall, transfer?: Transferable[]): unknown
  /** Measurements to show with the result. */
  details(): Record<string, string>
}

/** What draws the pages of a PDF is asked to do. */
export type Drawing =
  | { op: 'open'; pdfium: string; file: Uint8Array<ArrayBuffer> }
  | { op: 'page'; page: number; width: number; height: number }
  | { op: 'rows'; from: number; to: number }

/**
 * Python cannot wait for a promise, so it sleeps on shared memory until the answer is there.
 * `control` holds [state, size in bytes]; the answer is written to `data`. If it doesn't fit,
 * the models worker asks for more room and Python passes a bigger buffer.
 */
export interface Request {
  call: ModelCall | { op: 'resend' }
  control: SharedArrayBuffer
  data: SharedArrayBuffer
}

export const State = { waiting: 0, json: 1, bytes: 2, tooSmall: 3, failed: 4 } as const
