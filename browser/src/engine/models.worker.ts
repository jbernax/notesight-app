/**
 * Runs the recognition models, and starts the worker that draws PDF pages, which the Python worker
 * can't do itself because it sleeps while it waits. Serves only that worker, one call at a time.
 */

import * as ort from 'onnxruntime-web/wasm'
import { discard } from './memory'
import { type Drawing, type Feed, type Manifest, type ModelCall, type Request, State, type ToModels } from './protocol'

let engine = ''
let manifest: Manifest
let nextId = 1
const sessions = new Map<number, ort.InferenceSession>()
const tensors = new Map<number, ort.Tensor>()
let drawer: Worker | null = null
let unsent: { state: number; bytes: Uint8Array } | null = null

const arrayTypes = {
  float32: Float32Array,
  int64: BigInt64Array,
  int32: Int32Array,
  uint8: Uint8Array,
  bool: Uint8Array,
} as const

self.onmessage = ({ data }: MessageEvent<ToModels>) => {
  engine = data.engine
  manifest = data.manifest
  ort.env.logLevel = 'error'
  ort.env.wasm.numThreads = data.threads
  ort.env.wasm.wasmPaths = `${engine}${manifest.ort}/`
  data.python.onmessage = ({ data: request }: MessageEvent<Request>) => answer(request)
}

async function answer({ call, control, data }: Request): Promise<void> {
  if (call.op !== 'resend') {
    try {
      const value = await handle(call)
      unsent =
        value instanceof Uint8Array
          ? { state: State.bytes, bytes: value }
          : { state: State.json, bytes: encode(value) }
    } catch (error) {
      unsent = { state: State.failed, bytes: encode(error instanceof Error ? error.message : String(error)) }
    }
  }
  const { state, bytes } = unsent!
  const signal = new Int32Array(control)
  const fits = bytes.byteLength <= data.byteLength
  if (fits) {
    new Uint8Array(data).set(bytes)
    unsent = null
  }
  signal[1] = bytes.byteLength
  Atomics.store(signal, 0, fits ? state : State.tooSmall)
  Atomics.notify(signal, 0)
}

function release(ids: number[]): void {
  for (const id of ids) {
    const tensor = tensors.get(id)
    if (tensor) discard(tensor.data as Float32Array)
    tensors.delete(id)
  }
}

const encode = (value: unknown) => new TextEncoder().encode(JSON.stringify(value))

async function handle(call: ModelCall): Promise<unknown> {
  if (call.op === 'open') release(call.released)
  switch (call.op) {
    case 'hello':
      return true
    case 'open':
      return open(call.model)
    case 'run':
      return run(call)
    case 'read': {
      const { data } = tensors.get(call.tensor)!
      const view = data as Float32Array
      return new Uint8Array(view.buffer, view.byteOffset, view.byteLength)
    }
    case 'close':
      await sessions.get(call.session)?.release()
      sessions.delete(call.session)
      return true
    case 'draw':
      return draw(call.request)
    case 'stop drawing':
      drawer?.terminate()
      drawer = null
      return true
  }
}

function draw(request: Drawing): Promise<unknown> {
  drawer ??= new Worker(new URL('./draw.worker.ts', import.meta.url), { type: 'module' })
  return new Promise((resolve, reject) => {
    drawer!.onmessage = ({ data }) => (data.error ? reject(new Error(data.error)) : resolve(data.value ?? true))
    drawer!.onerror = (event) => reject(new Error(event.message || 'The PDF pages could not be drawn'))
    drawer!.postMessage(request, request.op === 'open' ? [request.file.buffer] : [])
  })
}

async function open(name: string) {
  const model = manifest.models[name]
  if (!model) throw new Error(`Model ${name} is not part of this site`)
  const response = await fetch(engine + model.file)
  if (!response.ok) throw new Error(`Could not load ${model.file} (${response.status})`)
  const bytes = new Uint8Array(await response.arrayBuffer())
  const session = await ort.InferenceSession.create(bytes, {
    executionProviders: ['wasm'],
    // Give memory back after each step instead of keeping it for the next one
    enableCpuMemArena: false,
    enableMemPattern: false,
  })
  discard(bytes)
  const id = nextId++
  sessions.set(id, session)
  return { session: id, inputs: session.inputNames, outputs: session.outputNames, metadata: model.metadata }
}

function toTensor(feed: Feed): ort.Tensor {
  if (typeof feed === 'number') return tensors.get(feed)!
  const ArrayType = arrayTypes[feed.dtype as keyof typeof arrayTypes]
  if (!ArrayType) throw new Error(`Unsupported number type ${feed.dtype}`)
  const data = new ArrayType(feed.bytes.buffer)
  return new ort.Tensor(feed.dtype as 'float32', data as Float32Array, feed.dims)
}

async function run(call: Extract<ModelCall, { op: 'run' }>) {
  const feeds = Object.fromEntries(call.names.map((name, i) => [name, toTensor(call.feeds[i])]))
  const results = await sessions.get(call.session)!.run(feeds, call.outputs)
  for (const feed of call.feeds) if (typeof feed !== 'number') discard(feed.bytes)
  release(call.released)
  return call.outputs.map((name) => {
    const id = nextId++
    tensors.set(id, results[name])
    return { id, dtype: results[name].type, dims: results[name].dims }
  })
}
