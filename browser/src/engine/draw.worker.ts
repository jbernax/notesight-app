/**
 * Draws the pages of one PDF and is then stopped. A page takes over 100 MB, and WebAssembly memory
 * is only given back for certain when its worker ends.
 */

import { Drawer, Pdf } from './pdf'
import type { Drawing } from './protocol'

let drawer: Drawer

self.onmessage = async ({ data }: MessageEvent<Drawing>) => {
  try {
    if (data.op === 'open') drawer = new Drawer(await Pdf.load(data.pdfium))
    const value = drawer.handle(data)
    self.postMessage({ value }, { transfer: value ? [value.buffer] : [] })
  } catch (error) {
    self.postMessage({ error: error instanceof Error ? error.message : String(error) })
  }
}
