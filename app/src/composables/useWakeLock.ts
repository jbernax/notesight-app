import { onMounted, onUnmounted } from 'vue'
import { call } from '../device/native'

/** Keeps the screen on while a score is open. */
export function useWakeLock() {
  let isActive = false

  async function requestWakeLock(): Promise<void> {
    isActive = true
    await call('keep-screen-on', { on: true })
  }

  async function releaseWakeLock(): Promise<void> {
    if (!isActive) return
    isActive = false
    await call('keep-screen-on', { on: false })
  }

  const whenShown = () => {
    if (document.visibilityState === 'visible' && isActive) void requestWakeLock()
  }
  onMounted(() => document.addEventListener('visibilitychange', whenShown))
  onUnmounted(() => {
    document.removeEventListener('visibilitychange', whenShown)
    void releaseWakeLock()
  })

  return { requestWakeLock, releaseWakeLock }
}
