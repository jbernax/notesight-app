/** Files the app makes. They leave the page in parts, so that a long recording needs little memory. */

import { call } from './native'

const PART = 768 * 1024

async function hand(name: string, blob: Blob): Promise<void> {
  await call('start-file', { name })
  for (let start = 0; start < blob.size; start += PART) {
    await call('add-to-file', {}, new Uint8Array(await blob.slice(start, start + PART).arrayBuffer()))
  }
}

/** Asks where to save it. */
export async function saveFile(blob: Blob, name: string): Promise<void> {
  await hand(name, blob)
  await call('save-file')
}

/** Offers the apps on the phone that can take it, such as mail or messages. */
export async function shareFile(blob: Blob, name: string): Promise<void> {
  await hand(name, blob)
  await call('share-file', { type: blob.type || 'application/octet-stream' })
}

export async function printPdf(blob: Blob, name: string): Promise<void> {
  await hand(name, blob)
  await call('print-file')
}
