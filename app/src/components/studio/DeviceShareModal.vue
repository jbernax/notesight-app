<script setup lang="ts">
/** Sends the score to another app of the phone, such as mail or messages. */
import { ref } from 'vue'
import { FileText, Music, Share2, Sparkles, X } from 'lucide-vue-next'
import { shareFile } from '../../device/files'
import { useBack } from '../../device/back'

const props = defineProps<{ musicXml: string; scoreTitle?: string }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const making = ref(false)
const problem = ref('')

useBack(() => {
  emit('close')
  return true
})

const kinds = [
  { name: 'PDF', icon: FileText, extension: 'pdf' },
  { name: 'MusicXML', icon: Sparkles, extension: 'musicxml' },
  { name: 'MIDI', icon: Music, extension: 'mid' },
] as const

async function make(extension: (typeof kinds)[number]['extension'], title: string): Promise<Blob> {
  if (extension === 'musicxml') return new Blob([props.musicXml], { type: 'application/vnd.recordare.musicxml+xml' })
  const { toMidi, toPdf } = await import('../../device/engraving')
  return extension === 'pdf' ? toPdf(props.musicXml, title) : toMidi(props.musicXml)
}

async function share(extension: (typeof kinds)[number]['extension']) {
  making.value = true
  problem.value = ''
  try {
    const title = props.scoreTitle || 'Score'
    await shareFile(await make(extension, title), `${title}.${extension}`)
    emit('close')
  } catch (error) {
    problem.value = error instanceof Error ? error.message : String(error)
  } finally {
    making.value = false
  }
}
</script>

<template>
  <div class="share-backdrop" @click.self="emit('close')">
    <div class="share-card" role="dialog" aria-modal="true" :aria-label="$t('scoreViewer.share')">
      <header>
        <Share2 :size="18" />
        <h3>{{ $t('scoreViewer.share') }}</h3>
        <button type="button" class="close" :aria-label="$t('common.close')" @click="emit('close')"><X :size="18" /></button>
      </header>
      <button v-for="kind in kinds" :key="kind.name" type="button" class="kind" :disabled="making" @click="share(kind.extension)">
        <component :is="kind.icon" :size="18" />
        <span>{{ kind.name }}</span>
      </button>
      <p v-if="making" role="status">{{ $t('common.loading') }}</p>
      <p v-if="problem" role="alert" class="problem">{{ problem }}</p>
    </div>
  </div>
</template>

<style scoped>
.share-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
  background: rgba(15, 23, 42, 0.72);
}

.share-card {
  width: 100%;
  max-width: 360px;
  padding: 1.25rem;
  display: grid;
  gap: 0.6rem;
  background: var(--bg-card);
  color: var(--text-primary);
  border: 1px solid var(--border);
  border-radius: 1rem;
}

header {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}

h3 {
  flex: 1;
  margin: 0;
  font-size: 1.1rem;
}

button {
  color: inherit;
  cursor: pointer;
}

.close {
  width: 40px;
  height: 40px;
  border: none;
  background: transparent;
}

.kind {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  min-height: 48px;
  padding: 0 1rem;
  font: inherit;
  font-weight: 600;
  background: var(--bg-hover);
  border: 1px solid var(--border);
  border-radius: 0.6rem;
}

.kind:disabled {
  opacity: 0.5;
}

p {
  margin: 0;
  font-size: 0.9rem;
}

.problem {
  color: var(--color-danger, #f87171);
}
</style>
