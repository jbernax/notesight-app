/**
 * Calls the app around this page (LocalSite.java in ../android). Android only shows the app
 * the address and headers of a request, so everything travels in headers.
 * The hidden page that reads scores has its own version: ../browser/src/app/native.ts
 */

const PART = 768 * 1024

export function toBase64(bytes: Uint8Array): string {
  // Much faster, but only in recent versions of Android's web view
  const native = (bytes as Uint8Array & { toBase64?(): string }).toBase64
  if (native) return native.call(bytes)
  const block = 0x8000
  let text = ''
  for (let start = 0; start < bytes.length; start += block) text += String.fromCharCode(...bytes.subarray(start, start + block))
  return btoa(text)
}

/** Headers may only have ASCII letters. */
const toHeader = (options: object) =>
  JSON.stringify(options).replace(/[\u007f-\uffff]/g, (letter) => `\\u${letter.charCodeAt(0).toString(16).padStart(4, '0')}`)

/** Fails with what the app says if it can't do it. */
export async function call(name: string, options: object = {}, data: Uint8Array = new Uint8Array()): Promise<Response> {
  // Tells the parts of this call from those of another that is made at the same time
  const parts = crypto.randomUUID()
  const send = async (path: string, bytes: Uint8Array) => {
    const headers = { 'X-Call': toHeader(options), 'X-Parts': parts, 'X-Data': toBase64(bytes) }
    const response = await fetch(`/native/${path}`, { headers, cache: 'no-store' })
    if (!response.ok) throw new Error(await response.text())
    return response
  }
  let start = 0
  for (; data.length - start > PART; start += PART) await send('part', data.subarray(start, start + PART))
  return send(name, data.subarray(start))
}
