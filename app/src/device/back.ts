/** The phone's Back button closes what is on top, and leaves the app only when nothing is. */

import { onMounted, onUnmounted } from 'vue'

/** Closes something and says so, or returns false. */
type Close = () => boolean

const open: Close[] = []

declare global {
  interface Window {
    /** Called by MainActivity.java. */
    notesightBack?: () => boolean
  }
}

window.notesightBack = () => [...open].reverse().some((close) => close())

/** What is mounted later is on top. */
export function useBack(close: Close): void {
  onMounted(() => open.push(close))
  onUnmounted(() => open.splice(open.indexOf(close), 1))
}
