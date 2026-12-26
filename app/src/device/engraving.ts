/** PDF and MIDI files, made on the phone with Verovio. */

import type { VerovioToolkit } from 'verovio/esm'
import { jsPDF } from 'jspdf'
import { svg2pdf } from 'svg2pdf.js'
import regular from './fonts/LiberationSerif-Regular.ttf?url'
import bold from './fonts/LiberationSerif-Bold.ttf?url'
import italic from './fonts/LiberationSerif-Italic.ttf?url'
import boldItalic from './fonts/LiberationSerif-BoldItalic.ttf?url'
import { t } from '../i18n'
import { toBase64 } from './native'

const FONTS = { normal: regular, bold, italic, bolditalic: boldItalic }
const A4 = { width: 210, height: 297 }
const PAGE = { pageWidth: 10 * A4.width, pageHeight: 10 * A4.height, scale: 40, adjustPageHeight: false, breaks: 'auto' }

let engraver: Promise<VerovioToolkit> | null = null

async function startEngraver(): Promise<VerovioToolkit> {
  const [{ default: createModule }, { VerovioToolkit }] = await Promise.all([import('verovio/wasm'), import('verovio/esm')])
  return new VerovioToolkit(await createModule())
}

/** Loads the score and hands the engraver to `use`. */
async function engrave<T>(musicxml: string, options: object, use: (toolkit: VerovioToolkit) => T | Promise<T>): Promise<T> {
  const toolkit = await (engraver ??= startEngraver())
  try {
    toolkit.setOptions({ inputFrom: 'musicxml', ...options })
    if (toolkit.loadData(musicxml)) return await use(toolkit)
  } catch (error) {
    // It can't go on after a crash: the next export needs a new one
    engraver = null
    console.warn('The engraver stopped:', error)
  }
  throw new Error(t('device.cannotExport'))
}

export async function toMidi(musicxml: string): Promise<Blob> {
  const midi = await engrave(musicxml, {}, (toolkit) => toolkit.renderToMIDI())
  const bytes = Uint8Array.from(atob(midi), (letter) => letter.charCodeAt(0))
  return new Blob([bytes], { type: 'audio/midi' })
}

export async function toPdf(musicxml: string, title: string): Promise<Blob> {
  const pdf = new jsPDF({ unit: 'mm', format: [A4.width, A4.height], compress: true })
  pdf.setProperties({ title, creator: 'NoteSight' })
  await Promise.all(
    Object.entries(FONTS).map(async ([style, url]) => {
      const font = new Uint8Array(await (await fetch(url)).arrayBuffer())
      pdf.addFileToVFS(`${style}.ttf`, toBase64(font))
      // The name the engraver gives to the font of titles and lyrics
      pdf.addFont(`${style}.ttf`, 'Times', style.replace('bolditalic', 'italic'), style.startsWith('bold') ? 'bold' : 'normal')
    }),
  )
  // Texts are measured in the page while they are drawn
  const stage = document.createElement('div')
  stage.style.cssText = 'position:absolute;left:-10000px;visibility:hidden'
  document.body.append(stage)
  try {
    await engrave(musicxml, PAGE, async (toolkit) => {
      for (let page = 1; page <= toolkit.getPageCount(); page++) {
        if (page > 1) pdf.addPage()
        stage.innerHTML = toolkit.renderToSVG(page)
        await svg2pdf(stage.querySelector('svg')!, pdf, { x: 0, y: 0, ...A4 })
      }
    })
  } finally {
    stage.remove()
  }
  return pdf.output('blob')
}
