/** The few PDFium calls the pipeline needs; python/pypdfium2 wraps them for Python. */

import { init, type WrappedPdfiumModule } from '@embedpdf/pdfium'
import type { Drawing } from './protocol'

const BGR = 2
const RENDER_ANNOTATIONS = 1
const PATH_OBJECT = 2
const FORM_OBJECT = 5
const MAX_FORM_DEPTH = 15

export class Pdf {
  private files = new Map<number, number>()
  private pixels = 0

  private constructor(private lib: WrappedPdfiumModule) {}

  static async load(wasmUrl: string): Promise<Pdf> {
    const response = await fetch(wasmUrl)
    if (!response.ok) throw new Error(`Could not load the PDF reader (${response.status})`)
    const lib = await init({ wasmBinary: await response.arrayBuffer() })
    lib.PDFiumExt_Init()
    return new Pdf(lib)
  }

  private get heap(): Uint8Array {
    return (this.lib.pdfium as unknown as { HEAPU8: Uint8Array }).HEAPU8
  }

  private withMemory<T>(size: number, use: (pointer: number) => T): T {
    const { malloc, free } = this.lib.pdfium.wasmExports as unknown as {
      malloc(size: number): number
      free(pointer: number): void
    }
    const pointer = malloc(size)
    if (!pointer) throw new Error('Not enough memory to read this PDF')
    try {
      return use(pointer)
    } finally {
      free(pointer)
    }
  }

  /** Returns 0 if the file is damaged or needs a password. */
  open(bytes: Uint8Array): number {
    const { malloc, free } = this.lib.pdfium.wasmExports as unknown as {
      malloc(size: number): number
      free(pointer: number): void
    }
    // PDFium reads from this memory for as long as the document is open
    const file = malloc(bytes.length)
    this.heap.set(bytes, file)
    const document = this.lib.FPDF_LoadMemDocument(file, bytes.length, '')
    if (document) this.files.set(document, file)
    else free(file)
    return document
  }

  close(document: number): void {
    this.lib.FPDF_CloseDocument(document)
    const { free } = this.lib.pdfium.wasmExports as unknown as { free(pointer: number): void }
    free(this.files.get(document)!)
    this.files.delete(document)
  }

  pageCount(document: number): number {
    return this.lib.FPDF_GetPageCount(document)
  }

  openPage(document: number, index: number): number {
    return this.lib.FPDF_LoadPage(document, index)
  }

  closePage(page: number): void {
    this.lib.FPDF_ClosePage(page)
  }

  size(page: number): [number, number] {
    return [this.lib.FPDF_GetPageWidthF(page), this.lib.FPDF_GetPageHeightF(page)]
  }

  /**
   * Draws the page on a white background. Returns a function that gives a range of its rows as
   * packed BGR pixels. Drawing only those rows would need less memory, but it smooths some edges
   * differently, enough to change a few notes.
   */
  draw(page: number, width: number, height: number): (from: number, to: number) => Uint8Array<ArrayBuffer> {
    const stride = width * 3
    const { malloc, free } = this.lib.pdfium.wasmExports as unknown as {
      malloc(size: number): number
      free(pointer: number): void
    }
    if (this.pixels) free(this.pixels)
    this.pixels = malloc(stride * height)
    if (!this.pixels) throw new Error('Not enough memory to read this PDF')
    const bitmap = this.lib.FPDFBitmap_CreateEx(width, height, BGR, this.pixels, stride)
    this.lib.FPDFBitmap_FillRect(bitmap, 0, 0, width, height, 0xffffffff)
    this.lib.FPDF_RenderPageBitmap(bitmap, page, 0, 0, width, height, 0, RENDER_ANNOTATIONS)
    this.lib.FPDFBitmap_Destroy(bitmap)
    return (from, to) => this.heap.slice(this.pixels + stride * from, this.pixels + stride * to) as Uint8Array<ArrayBuffer>
  }

  /** The page's text as UTF-16, and [left, bottom, right, top] of each character. */
  text(page: number): { utf16: Uint8Array; boxes: Uint8Array } {
    const textPage = this.lib.FPDFText_LoadPage(page)
    try {
      const count = this.lib.FPDFText_CountChars(textPage)
      const hasText = (i: number) => this.lib.FPDFText_GetTextIndexFromCharIndex(textPage, i) !== -1
      let first = 0
      let last = count - 1
      while (first <= last && !hasText(first)) first++
      while (last >= first && !hasText(last)) last--

      let utf16 = new Uint8Array()
      if (first <= last) {
        const room = 2 * (last - first + 2)
        utf16 = this.withMemory(room, (buffer) => {
          const written = this.lib.FPDFText_GetText(textPage, first, last - first + 1, buffer)
          return this.heap.slice(buffer, buffer + 2 * Math.max(0, written - 1))
        })
      }
      const boxes = new Float64Array(4 * Math.max(0, count))
      this.withMemory(32, (sides) => {
        for (let i = 0; i < count; i++) {
          const found = this.lib.FPDFText_GetCharBox(textPage, i, sides, sides + 16, sides + 8, sides + 24)
          boxes.set(found ? new Float64Array(this.heap.slice(sides, sides + 32).buffer) : [NaN, NaN, NaN, NaN], 4 * i)
        }
      })
      return { utf16, boxes: new Uint8Array(boxes.buffer) }
    } finally {
      this.lib.FPDFText_ClosePage(textPage)
    }
  }

  /** [left, bottom, right, top] of every drawn path, including those inside grouped objects. */
  pathBounds(page: number): Uint8Array {
    const found: number[] = []
    const visit = (count: number, get: (i: number) => number, depth: number) => {
      for (let i = 0; i < count; i++) {
        const object = get(i)
        const type = this.lib.FPDFPageObj_GetType(object)
        if (type === PATH_OBJECT) {
          this.withMemory(16, (sides) => {
            if (this.lib.FPDFPageObj_GetBounds(object, sides, sides + 4, sides + 8, sides + 12))
              found.push(...new Float32Array(this.heap.slice(sides, sides + 16).buffer))
          })
        } else if (type === FORM_OBJECT && depth < MAX_FORM_DEPTH - 1) {
          visit(this.lib.FPDFFormObj_CountObjects(object), (j) => this.lib.FPDFFormObj_GetObject(object, j), depth + 1)
        }
      }
    }
    visit(this.lib.FPDFPage_CountObjects(page), (i) => this.lib.FPDFPage_GetObject(page, i), 0)
    return new Uint8Array(new Float32Array(found).buffer)
  }
}

/** Draws the pages of one PDF, strip by strip. */
export class Drawer {
  private document = 0
  private rows: ReturnType<Pdf['draw']> | null = null

  constructor(private pdf: Pdf) {}

  handle(request: Drawing): Uint8Array<ArrayBuffer> | null {
    if (request.op === 'rows') return this.rows!(request.from, request.to)
    if (request.op === 'open') {
      this.document = this.pdf.open(request.file)
      return null
    }
    const page = this.pdf.openPage(this.document, request.page)
    this.rows = this.pdf.draw(page, request.width, request.height)
    this.pdf.closePage(page)
    return null
  }
}
