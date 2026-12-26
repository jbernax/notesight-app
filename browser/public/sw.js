/*
 * Runs between the page and the network. It does three things:
 *
 *  1. Privacy: refuses every request that is not a plain download from this same site, for the
 *     page and its workers alike. There is no way for a score to be sent anywhere.
 *  2. Isolation: adds the headers browsers require for multi-threaded WebAssembly, which static
 *     hosts such as GitHub Pages cannot set.
 *  3. Offline: keeps the engine (about 140 MB) so it is downloaded only once.
 */

const CACHE = 'notesight-engine'

const POLICY = [
  "default-src 'none'",
  "script-src 'self' 'wasm-unsafe-eval'",
  "worker-src 'self'",
  "connect-src 'self'",
  "img-src 'self' blob: data:",
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self' data:",
  "base-uri 'none'",
  "form-action 'none'",
  "frame-ancestors 'none'",
].join('; ')

const scope = new URL(self.registration.scope)
// Every file under engine/ and assets/ has its version or content hash in its path
const isPermanent = (url) =>
  url.pathname.startsWith(scope.pathname) &&
  /^(engine|assets)\//.test(url.pathname.slice(scope.pathname.length)) &&
  !url.pathname.endsWith('/manifest.json')

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url)
  if (url.origin !== scope.origin || event.request.method !== 'GET') {
    event.respondWith(Response.error())
    return
  }
  event.respondWith(answer(event, url).then(withHeaders))
})

async function answer(event, url) {
  const cache = await caches.open(CACHE)
  const saved = await cache.match(url.href)
  if (saved && isPermanent(url)) return saved
  try {
    const response = await fetch(event.request)
    if (response.status === 200) {
      const copy = response.clone()
      // Private windows and full disks refuse to store it: the page still works, just not offline
      event.waitUntil(cache.put(url.href, copy).catch(() => {}))
    }
    return response
  } catch (error) {
    if (saved) return saved
    throw error
  }
}

function withHeaders(response) {
  if (response.type === 'opaqueredirect' || response.status === 0) return response
  const headers = new Headers(response.headers)
  headers.set('Cross-Origin-Opener-Policy', 'same-origin')
  headers.set('Cross-Origin-Embedder-Policy', 'require-corp')
  headers.set('Cross-Origin-Resource-Policy', 'same-origin')
  headers.set('Content-Security-Policy', POLICY)
  headers.set('Referrer-Policy', 'no-referrer')
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers })
}

// The page sends the list of current engine files after an update; anything older is deleted
self.addEventListener('message', (event) => {
  if (event.data?.type !== 'keep') return
  const keep = new Set(event.data.files.map((file) => new URL(`engine/${file}`, scope).href))
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE)
      for (const request of await cache.keys()) {
        const isEngine = request.url.startsWith(new URL('engine/', scope).href)
        if (isEngine && isPermanent(new URL(request.url)) && !keep.has(request.url)) await cache.delete(request)
      }
    })(),
  )
})
