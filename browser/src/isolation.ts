/**
 * Multi-threaded WebAssembly needs headers that static hosts can't send. The service worker
 * adds them, but only from the second load on, so the very first visit reloads itself once.
 */

const LAST_RELOAD = 'notesight-isolation-reload'

export async function isolate(): Promise<boolean> {
  if (!('serviceWorker' in navigator)) return false
  await navigator.serviceWorker.register('sw.js')
  if (window.crossOriginIsolated && navigator.serviceWorker.controller) return true
  await navigator.serviceWorker.ready
  if (Date.now() - Number(sessionStorage.getItem(LAST_RELOAD)) < 10_000) return false
  sessionStorage.setItem(LAST_RELOAD, String(Date.now()))
  location.reload()
  return new Promise(() => {})
}
