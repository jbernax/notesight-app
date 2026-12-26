import { onMounted, onUnmounted } from 'vue'

type Player = { getSnapshot(): { status: string }; pause(): void }

/** Behind other apps Android slows the page down, so the cursor would fall behind the sound. */
export function usePauseWhenHidden(player: Player): void {
  const pause = () => {
    if (document.hidden && player.getSnapshot().status === 'playing') player.pause()
  }
  onMounted(() => document.addEventListener('visibilitychange', pause))
  onUnmounted(() => document.removeEventListener('visibilitychange', pause))
}
