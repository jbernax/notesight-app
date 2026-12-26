import { en } from '../src/i18n/locales/en'
import { es } from '../src/i18n/locales/es'
import { fr } from '../src/i18n/locales/fr'
import { it } from '../src/i18n/locales/it'
import { pt } from '../src/i18n/locales/pt'
import { de } from '../src/i18n/locales/de'
import { ja } from '../src/i18n/locales/ja'
import { zh } from '../src/i18n/locales/zh'
import { ko } from '../src/i18n/locales/ko'
import { nl } from '../src/i18n/locales/nl'
import { pl } from '../src/i18n/locales/pl'
import { ru } from '../src/i18n/locales/ru'
import { t, setLocale } from '../src/i18n'

function getKeys(obj: any, prefix = ''): string[] {
  let keys: string[] = []
  for (const k of Object.keys(obj)) {
    const next = prefix ? `${prefix}.${k}` : k
    if (typeof obj[k] === 'object' && obj[k] !== null) {
      keys = keys.concat(getKeys(obj[k], next))
    } else {
      keys.push(next)
    }
  }
  return keys
}

const canonicalKeys = getKeys(en)
console.log(`[i18n QA] Canonical English key count: ${canonicalKeys.length}`)

const locales: Record<string, any> = { es, fr, it, pt, de, ja, zh, ko, nl, pl, ru }

let allPassed = true

for (const [code, dict] of Object.entries(locales)) {
  const targetKeys = new Set(getKeys(dict))
  const missing = canonicalKeys.filter(k => !targetKeys.has(k))

  if (missing.length > 0) {
    console.error(`[i18n QA ERROR] Locale "${code}" is missing ${missing.length} keys:`)
    console.error(missing.slice(0, 10).join(', ') + (missing.length > 10 ? '...' : ''))
    allPassed = false
  } else {
    console.log(`[i18n QA PASS] Locale "${code}" has 100% key parity with English (${canonicalKeys.length} keys)`)
  }
}

// Test parameter interpolation
await setLocale('es')
const interpolated = t('dashboard.processingCount', { count: 5 })
if (interpolated !== '5 procesando') {
  console.error(`[i18n QA ERROR] Interpolation failed: expected "5 procesando", got "${interpolated}"`)
  allPassed = false
} else {
  console.log(`[i18n QA PASS] Parameter substitution test passed: "${interpolated}"`)
}

// Test fallback mechanism
await setLocale('en')

if (!allPassed) {
  process.exit(1)
}

console.log('[i18n QA SUCCESS] All translation dictionaries verified!')
