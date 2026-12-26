/** In the Android app: the app runs the models, and PDF pages are drawn in this same worker. */

import { Drawer, Pdf } from '../engine/pdf'
import type { Manifest, ModelCall, ModelsLink, TensorInfo } from '../engine/protocol'
import { callAndWait, waited } from './native'

const PACK_FROM = 16384
const LARGE = 1 << 20
const VALUES = 255
const OTHER = 255

/**
 * The models take pictures as 4-byte numbers, but with only about 256 different values. Sends those
 * as a table of 255 values, one byte per number that says which value it is, and at the end the
 * numbers that found no room in the table.
 */
function pack(bytes: Uint8Array): Uint8Array | null {
  const numbers = new Uint32Array(bytes.buffer, bytes.byteOffset, bytes.length / 4)
  const table = new Uint32Array(VALUES)
  const codes = new Uint8Array(numbers.length)
  const others: number[] = []
  // Slot in a hash table -> value and its place in the table, plus one
  const slots = new Uint32Array(1024)
  const places = new Uint16Array(1024)
  let used = 0
  for (let i = 0; i < numbers.length; i++) {
    const value = numbers[i]
    let slot = Math.imul(value ^ (value >>> 15), 0x9e3779b1) >>> 22
    while (places[slot] && slots[slot] !== value) slot = (slot + 1) & 1023
    if (places[slot]) codes[i] = places[slot] - 1
    else if (used < VALUES) {
      codes[i] = used
      table[used++] = value
      slots[slot] = value
      places[slot] = used
    } else {
      codes[i] = OTHER
      others.push(value)
      if (others.length > numbers.length / 16) return null
    }
  }
  const packed = new Uint8Array(table.byteLength + codes.length + 4 * others.length)
  packed.set(new Uint8Array(table.buffer))
  packed.set(codes, table.byteLength)
  packed.set(new Uint8Array(new Uint32Array(others).buffer), table.byteLength + codes.length)
  return packed
}

function same(a: Uint8Array, b: Uint8Array): boolean {
  if (a.length !== b.length) return false
  const [first, second] = [a, b].map((bytes) => new Uint32Array(bytes.buffer, bytes.byteOffset, bytes.length / 4))
  for (let i = 0; i < first.length; i++) if (first[i] !== second[i]) return false
  return true
}

const json = (bytes: Uint8Array): unknown => JSON.parse(new TextDecoder().decode(bytes))

export class NativeModels implements ModelsLink {
  private drawer: Drawer | null = null
  /** The last large result. Python passes the encoder's on to the decoder, so it needn't travel back. */
  private large: { id: number; bytes: Uint8Array } | null = null

  constructor(
    private engine: string,
    private manifest: Manifest,
  ) {}

  async connect(): Promise<void> {}

  details = () => ({ 'Waiting for the models': `${waited.seconds.toFixed(1)} s (${waited.calls} calls)` })

  async prepare(isPdf: boolean): Promise<void> {
    this.drawer = isPdf ? new Drawer(await Pdf.load(`${this.engine}${this.manifest.pdfium}/pdfium.wasm`)) : null
  }

  ask(call: ModelCall): unknown {
    try {
      return this.answer(call)
    } finally {
      if ('released' in call && this.large && call.released.includes(this.large.id)) this.large = null
    }
  }

  private answer(call: ModelCall): unknown {
    switch (call.op) {
      case 'hello':
        return true
      case 'open': {
        const model = this.manifest.models[call.model]
        if (!model) throw new Error(`Model ${call.model} is not part of this app`)
        const opened = json(callAndWait('open', { file: model.file, released: call.released })) as object
        return { ...opened, metadata: model.metadata }
      }
      case 'run':
        return this.run(call)
      case 'read':
        return this.keep(call.tensor, callAndWait('read', { tensor: call.tensor }))
      case 'close':
        return json(callAndWait('close', { session: call.session }))
      case 'draw':
        return this.drawer!.handle(call.request) ?? true
      case 'stop drawing':
        this.drawer = null
        return true
    }
  }

  private run(call: Extract<ModelCall, { op: 'run' }>): TensorInfo[] {
    const sent: Uint8Array[] = []
    const feeds = call.feeds.map((feed) => {
      if (typeof feed === 'number') return feed
      if (this.large && same(this.large.bytes, feed.bytes)) return this.large.id
      const packed = feed.dtype === 'float32' && feed.bytes.length > PACK_FROM ? pack(feed.bytes) : null
      sent.push(packed ?? feed.bytes)
      return { dtype: feed.dtype, dims: feed.dims, bytes: (packed ?? feed.bytes).length, packed: packed !== null }
    })
    const data = new Uint8Array(sent.reduce((sum, bytes) => sum + bytes.length, 0))
    let end = 0
    for (const bytes of sent) {
      data.set(bytes, end)
      end += bytes.length
    }
    const answer = callAndWait('run', { ...call, feeds }, data)
    // The size of the list, the list, and the numbers of the tensors Python has read before
    const listed = new DataView(answer.buffer).getUint32(0)
    const tensors = json(answer.subarray(4, 4 + listed)) as (TensorInfo & { bytes: number })[]
    let start = 4 + listed
    for (const tensor of tensors) {
      if (tensor.bytes < 0) continue
      tensor.data = this.keep(tensor.id, answer.slice(start, start + tensor.bytes))
      start += tensor.bytes
    }
    return tensors
  }

  private keep(id: number, bytes: Uint8Array<ArrayBuffer>): Uint8Array<ArrayBuffer> {
    if (bytes.length > LARGE) this.large = { id, bytes }
    return bytes
  }
}
