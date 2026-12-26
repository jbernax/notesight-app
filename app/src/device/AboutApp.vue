<script setup lang="ts">
/** The last part of the settings. */
import { onMounted, ref } from 'vue'
import { t } from '../i18n'
import { call } from './native'

/** From the file SOURCE_ADDRESS. The licence asks for it. */
const source = __SOURCE_ADDRESS__
const details = ref<[string, string][]>([])
const copied = ref(false)

onMounted(async () => {
  details.value = Object.entries((await (await call('last-details')).json()) as Record<string, string>)
})

async function copy() {
  await navigator.clipboard.writeText([...details.value, ['Web view', navigator.userAgent]].map(([name, value]) => `${name}: ${value}`).join('\n'))
  copied.value = true
}
</script>

<template>
  <div class="settings-section about">
    <label class="section-label">{{ t('device.aboutTitle') }}</label>
    <p>{{ t('device.privacy') }}</p>
    <p>{{ t('device.keepCopies') }}</p>
    <p><a href="/licenses.txt">{{ t('device.licences') }}</a></p>
    <p v-if="source">{{ t('device.source') }}: <span class="address">{{ source }}</span></p>
    <details v-if="details.length > 0">
      <summary>{{ t('device.lastReading') }}</summary>
      <dl>
        <template v-for="[name, value] in details" :key="name">
          <dt>{{ name }}</dt>
          <dd>{{ value }}</dd>
        </template>
      </dl>
      <button type="button" @click="copy">{{ copied ? t('scoreViewer.copied') : t('device.copyDetails') }}</button>
    </details>
  </div>
</template>

<style scoped>
p,
details {
  margin: 0.6rem 0;
  font-size: 0.92rem;
  line-height: 1.5;
  color: var(--text-secondary);
}

/* The app can't open web addresses, so this one can be copied */
.address {
  user-select: all;
  overflow-wrap: anywhere;
  color: var(--text-primary);
}

a {
  color: var(--color-primary);
}

summary {
  padding: 0.5rem 0;
  cursor: pointer;
}

dt {
  margin-top: 0.4rem;
  font-size: 0.82rem;
}

dd {
  margin: 0;
  color: var(--text-primary);
}

button {
  margin-top: 0.8rem;
  min-height: 44px;
  padding: 0 1rem;
  font: inherit;
  color: var(--text-primary);
  background: var(--bg-hover);
  border: 1px solid var(--border);
  border-radius: 0.6rem;
}
</style>
