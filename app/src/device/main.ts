import { createApp, watch } from 'vue'
import '../style.css'
import App from '../App.vue'
import { currentLocale, t, translations } from '../i18n'
import { call } from './native'

// A phone on its side is wider than the layout for phones goes (768 pixels), but not a small computer
const viewport = document.querySelector<HTMLMetaElement>('meta[name=viewport]')!
function fitPhone(): void {
  const { width, height } = screen
  const size = width > 768 && height < 600 ? 'width=768' : 'width=device-width, initial-scale=1'
  viewport.content = `${size}, viewport-fit=cover`
}
fitPhone()
window.addEventListener('resize', fitPhone)

// What the app says in notifications, in the language chosen here
watch(
  () => translations[currentLocale.value],
  ({ device }) => void call('texts', device),
  { immediate: true },
)

// Version 0.2 kept a second copy of every score that was opened, also after it was deleted
indexedDB.deleteDatabase('notesight_offline_db')

const app = createApp(App)
app.config.globalProperties.$t = t
app.mount('#app')
