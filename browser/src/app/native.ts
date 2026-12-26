/**
 * Calls from the page to the Android app around it (see android/).
 *
 * The app answers the page's requests itself; there is no server and nothing is sent. It can see
 * the address and the headers of a request but not its body, so everything travels in headers.
 */

const CALL = 'X-Call'
const DATA = 'X-Data'
const PARTS = 'X-Parts'
const PART = 768 * 1024

const url = (name: string) => new URL(`/native/${name}`, self.location.href).href

function toBase64(bytes: Uint8Array): string {
  const native = (bytes as Uint8Array & { toBase64?(): string }).toBase64
  if (native) return native.call(bytes)
  let text = ''
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768))
  return btoa(text)
}

// Headers only take plain characters, and titles can have any
const toHeader = (options: object) =>
  JSON.stringify(options).replace(/[^ -~]/g, (letter) => `\\u${letter.charCodeAt(0).toString(16).padStart(4, '0')}`)

/** The parts of the data that have to be sent first, and the rest, which goes with the call. */
function split(data: Uint8Array): { parts: Uint8Array[]; rest: Uint8Array } {
  const parts: Uint8Array[] = []
  let start = 0
  for (; data.length - start > PART; start += PART) parts.push(data.subarray(start, start + PART))
  return { parts, rest: data.subarray(start) }
}

export async function call(name: string, options: object = {}, data = new Uint8Array()): Promise<Response> {
  const send = async (to: string, headers: Record<string, string>) => {
    const response = await fetch(url(to), { headers, cache: 'no-store' })
    if (!response.ok) throw new Error(await response.text())
    return response
  }
  const { parts, rest } = split(data)
  // Tells them from the parts of another call that is made at the same time
  const group = crypto.randomUUID()
  for (const part of parts) await send('part', { [PARTS]: group, [DATA]: toBase64(part) })
  return send(name, { [CALL]: toHeader(options), [PARTS]: group, [DATA]: toBase64(rest) })
}

/** What `callAndWait` took so far. */
export const waited = { seconds: 0, calls: 0 }

/** The same from a worker, which stops until the answer is there. */
export function callAndWait(name: string, options: object, data = new Uint8Array()): Uint8Array<ArrayBuffer> {
  const send = (to: string, headers: Record<string, string>) => {
    const request = new XMLHttpRequest()
    request.open('GET', url(to), false)
    request.responseType = 'arraybuffer'
    for (const [header, value] of Object.entries(headers)) request.setRequestHeader(header, value)
    request.send()
    const bytes = new Uint8Array(request.response as ArrayBuffer)
    if (request.status !== 200) throw new Error(new TextDecoder().decode(bytes) || `The app did not answer (${request.status})`)
    return bytes
  }
  const started = performance.now()
  const { parts, rest } = split(data)
  // Tells them from the parts of another call that is made at the same time
  const group = crypto.randomUUID()
  for (const part of parts) send('part', { [PARTS]: group, [DATA]: toBase64(part) })
  const answer = send(name, { [CALL]: toHeader(options), [PARTS]: group, [DATA]: toBase64(rest) })
  waited.seconds += (performance.now() - started) / 1000
  waited.calls += parts.length + 1
  return answer
}
