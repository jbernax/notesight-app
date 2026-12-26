import { ref } from 'vue'
import { call } from '../device/native'

export const isMobileImmersiveMode = ref(false)
export const mobileWorkspaceTab = ref<'library' | 'create'>('library')
export const activeProcessingCount = ref(0)

/** A short buzz after a tap. */
export function triggerHapticLight(): void {
  navigator.vibrate?.(10)
}

/** A slightly longer one, such as when a bar is selected. */
export function triggerHapticMedium(): void {
  navigator.vibrate?.(20)
}

/** Colors Android's bars like the theme. */
export function setStatusBarStyle(isDark: boolean, color: string): void {
  void call('bars', { dark: isDark, color })
}
