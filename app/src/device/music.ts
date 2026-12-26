/** Opens a MusicXML file, plain or compressed (.mxl). */

import JSZip from 'jszip'

export async function readMusicFile(file: File): Promise<string> {
  if (!/\.mxl$/i.test(file.name)) return decode(await file.arrayBuffer())
  const zip = await JSZip.loadAsync(file)
  const container = await zip.file('META-INF/container.xml')?.async('string')
  const path = container && new DOMParser().parseFromString(container, 'application/xml').querySelector('rootfile')?.getAttribute('full-path')
  const music = path ? zip.file(path) : null
  if (!music) throw new Error('No music in this file')
  return decode(await music.async('arraybuffer'))
}

/** Some programs write UTF-16, which starts with a mark. */
function decode(bytes: ArrayBuffer): string {
  const [first, second] = new Uint8Array(bytes)
  const encoding = first === 0xfe && second === 0xff ? 'utf-16be' : first === 0xff && second === 0xfe ? 'utf-16le' : 'utf-8'
  return new TextDecoder(encoding).decode(bytes)
}
