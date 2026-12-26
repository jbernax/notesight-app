<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { preferences, type AppTheme } from '../composables/useSettings'
import { INSTRUMENT_OPTIONS } from '../audio/synth'
import AboutApp from '../device/AboutApp.vue'
import { t, currentLocale, setLocale, SUPPORTED_LOCALES, type SupportedLocale } from '../i18n'

const props = defineProps<{ isOpen: boolean }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const setTheme = (theme: AppTheme) => {
  preferences.value.theme = theme
}

const handleKeyDown = (e: KeyboardEvent) => {
  if (e.key === 'Escape' && props.isOpen) {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', handleKeyDown))
onUnmounted(() => window.removeEventListener('keydown', handleKeyDown))
</script>

<template>
  <teleport to="body">
    <div v-if="isOpen" class="settings-modal-backdrop" @click="emit('close')">
      <div class="settings-modal-card" @click.stop role="dialog" aria-modal="true" aria-labelledby="settings-title">
        
        <!-- Header -->
        <div class="settings-header">
          <div class="settings-title-group">
            <div class="settings-icon-wrapper">
              <svg class="settings-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
                <circle cx="12" cy="7" r="4"></circle>
              </svg>
            </div>
            <div>
              <h3 id="settings-title" class="settings-title">{{ t('settings.title') }}</h3>
              <p class="settings-subtitle">{{ t('settings.subtitle') }}</p>
            </div>
          </div>
          <button class="settings-close-btn" @click="emit('close')" :aria-label="t('common.close')">✕</button>
        </div>

        <!-- Body Content -->
        <div class="settings-body">
          

          <div class="tab-pane">
            <!-- Language & Localization -->
            <div class="settings-section">
              <label class="section-label">{{ t('settings.language.title') }}</label>
              <p class="section-desc">{{ t('settings.language.description') }}</p>
              
              <div class="setting-item">
                <span class="setting-item-label">{{ t('settings.language.selectLabel') }}</span>
                <select :value="currentLocale" @change="setLocale(($event.target as HTMLSelectElement).value as SupportedLocale)" class="setting-select">
                  <option v-for="loc in SUPPORTED_LOCALES" :key="loc.code" :value="loc.code">
                    {{ loc.flag }} {{ loc.native }} ({{ loc.label }})
                  </option>
                </select>
              </div>
            </div>

            <!-- Studio Color / Theme -->
            <div class="settings-section">
              <label class="section-label">{{ t('settings.theme.title') }}</label>
              <p class="section-desc">{{ t('settings.theme.description') }}</p>
              
              <div class="theme-choice-grid">
                <!-- System Auto -->
                <button 
                  type="button"
                  class="theme-choice-card"
                  :class="{ 'selected': preferences.theme === 'system' }"
                  @click="setTheme('system')"
                >
                  <div class="theme-preview system-preview">
                    <div class="preview-header"></div>
                    <div class="preview-content">
                      <div class="preview-line w-full"></div>
                      <div class="preview-line w-2-3"></div>
                    </div>
                  </div>
                  <div class="theme-choice-info">
                    <svg class="choice-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect>
                      <line x1="8" y1="21" x2="16" y2="21"></line>
                      <line x1="12" y1="17" x2="12" y2="21"></line>
                    </svg>
                    <span class="choice-name">{{ t('settings.theme.system') }}</span>
                  </div>
                </button>

                <!-- Dark Studio -->
                <button 
                  type="button"
                  class="theme-choice-card"
                  :class="{ 'selected': preferences.theme === 'dark' }"
                  @click="setTheme('dark')"
                >
                  <div class="theme-preview dark-preview">
                    <div class="preview-header"></div>
                    <div class="preview-content">
                      <div class="preview-line w-full"></div>
                      <div class="preview-line w-2-3"></div>
                    </div>
                  </div>
                  <div class="theme-choice-info">
                    <svg class="choice-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
                    </svg>
                    <span class="choice-name">{{ t('settings.theme.dark') }}</span>
                  </div>
                </button>

                <!-- Clean Light -->
                <button 
                  type="button"
                  class="theme-choice-card"
                  :class="{ 'selected': preferences.theme === 'light' }"
                  @click="setTheme('light')"
                >
                  <div class="theme-preview light-preview">
                    <div class="preview-header"></div>
                    <div class="preview-content">
                      <div class="preview-line w-full"></div>
                      <div class="preview-line w-2-3"></div>
                    </div>
                  </div>
                  <div class="theme-choice-info">
                    <svg class="choice-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <circle cx="12" cy="12" r="5"></circle>
                      <line x1="12" y1="1" x2="12" y2="3"></line>
                      <line x1="12" y1="21" x2="12" y2="23"></line>
                      <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
                      <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
                      <line x1="1" y1="12" x2="3" y2="12"></line>
                      <line x1="21" y1="12" x2="23" y2="12"></line>
                      <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
                      <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
                    </svg>
                    <span class="choice-name">{{ t('settings.theme.cleanLight') }}</span>
                  </div>
                </button>

                <!-- Classical Parchment -->
                <button 
                  type="button"
                  class="theme-choice-card"
                  :class="{ 'selected': preferences.theme === 'parchment' }"
                  @click="setTheme('parchment')"
                >
                  <div class="theme-preview parchment-preview">
                    <div class="preview-header"></div>
                    <div class="preview-content">
                      <div class="preview-line w-full"></div>
                      <div class="preview-line w-2-3"></div>
                    </div>
                  </div>
                  <div class="theme-choice-info">
                    <svg class="choice-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>
                      <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>
                    </svg>
                    <span class="choice-name">{{ t('settings.theme.parchment') }}</span>
                  </div>
                </button>

                <!-- High Contrast -->
                <button 
                  type="button"
                  class="theme-choice-card"
                  :class="{ 'selected': preferences.theme === 'high-contrast' }"
                  @click="setTheme('high-contrast')"
                >
                  <div class="theme-preview contrast-preview">
                    <div class="preview-header"></div>
                    <div class="preview-content">
                      <div class="preview-line w-full"></div>
                      <div class="preview-line w-2-3"></div>
                    </div>
                  </div>
                  <div class="theme-choice-info">
                    <svg class="choice-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                      <circle cx="12" cy="12" r="10"></circle>
                      <path d="M12 2a10 10 0 0 1 0 20z" fill="currentColor"></path>
                    </svg>
                    <span class="choice-name">{{ t('settings.theme.highContrast') }}</span>
                  </div>
                </button>
              </div>
            </div>

            <!-- Audio Timbre -->
            <div class="settings-section">
              <label class="section-label">{{ t('settings.playbackSection.title') }}</label>
              <div class="setting-item">
                <span class="setting-item-label">{{ t('settings.playbackSection.defaultInstrument') }}</span>
                <select v-model="preferences.defaultInstrument" class="setting-select">
                  <option v-for="inst in INSTRUMENT_OPTIONS" :key="inst.id" :value="inst.id">
                    {{ inst.name }}
                  </option>
                </select>
              </div>

              <div class="setting-item">
                <div class="setting-item-text">
                  <span class="setting-item-label">{{ t('settings.playbackSection.defaultTempo') }}</span>
                  <span class="setting-item-hint">{{ t('settings.playbackSection.tempoHint') }}</span>
                </div>
                <div class="bpm-slider-row">
                  <input 
                    type="range" 
                    min="40" 
                    max="220" 
                    step="5" 
                    v-model.number="preferences.defaultBpm" 
                    class="bpm-slider" 
                  />
                  <span class="bpm-number">{{ preferences.defaultBpm }} BPM</span>
                </div>
              </div>

              <div class="setting-item toggle-item">
                <div class="setting-item-text">
                  <span class="setting-item-label">{{ t('settings.playbackSection.autoFollowCursor') }}</span>
                  <span class="setting-item-hint">{{ t('settings.playbackSection.autoFollowHint') }}</span>
                </div>
                <label class="toggle-switch">
                  <input type="checkbox" v-model="preferences.autoFollowCursor" />
                  <span class="toggle-slider"></span>
                </label>
              </div>

              <div class="setting-item toggle-item">
                <div class="setting-item-text">
                  <span class="setting-item-label">{{ t('settings.playbackSection.metronomeCountIn') }}</span>
                  <span class="setting-item-hint">{{ t('settings.playbackSection.countInHint') }}</span>
                </div>
                <label class="toggle-switch">
                  <input type="checkbox" v-model="preferences.metronomeCountIn" />
                  <span class="toggle-slider"></span>
                </label>
              </div>
            </div>

            <!-- Notation Scaling -->
            <div class="settings-section">
              <label class="section-label">{{ t('settings.viewSection.title') }}</label>
              <div class="setting-item">
                <span class="setting-item-label">{{ t('settings.viewSection.defaultZoom') }}</span>
                <select v-model.number="preferences.defaultZoom" class="setting-select">
                  <option :value="75">75%</option>
                  <option :value="100">100%</option>
                  <option :value="125">125%</option>
                  <option :value="150">150%</option>
                </select>
              </div>
            </div>

            <AboutApp />
          </div>

        </div>

        <!-- Footer -->
        <div class="settings-footer">
          <span class="auto-save-hint">✓ {{ t('settings.autoSavedHint') }}</span>
          <button class="settings-done-btn" @click="emit('close')">{{ t('common.done') }}</button>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.settings-modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.68);
  backdrop-filter: blur(4px);
  z-index: 9500;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  animation: fadeIn 0.2s ease;
}

@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.settings-modal-card {
  background: var(--bg-card, #151b28);
  border: 1px solid var(--border, #28334a);
  border-radius: 16px;
  width: 100%;
  max-width: 680px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  box-shadow: var(--shadow-lg, 0 25px 50px -12px rgba(0, 0, 0, 0.5));
  color: var(--text-primary, #e2e8f0);
}

.settings-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px 16px 24px;
  border-bottom: 1px solid var(--border, #28334a);
}

.settings-title-group {
  display: flex;
  align-items: center;
  gap: 12px;
}

.settings-icon-wrapper {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--color-primary-light, rgba(37, 99, 235, 0.15));
  color: var(--color-primary, #3b82f6);
  display: flex;
  align-items: center;
  justify-content: center;
}

.settings-icon {
  width: 20px;
  height: 20px;
}

.settings-title {
  font-size: 1.15rem;
  font-weight: 700;
  margin: 0;
  color: var(--text-primary);
}

.settings-subtitle {
  font-size: 0.8rem;
  color: var(--text-secondary, #94a3b8);
  margin-top: 2px;
}

.settings-close-btn {
  background: transparent;
  border: none;
  color: var(--text-secondary, #94a3b8);
  font-size: 1.2rem;
  cursor: pointer;
  padding: 6px;
  border-radius: 6px;
  transition: all 0.15s ease;
}

.settings-close-btn:hover {
  background: var(--bg-subtle, rgba(255, 255, 255, 0.08));
  color: var(--text-primary, #fff);
}

/* Body */
.settings-body {
  padding: 24px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.tab-pane {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

/* Cards & Components */

.card-desc {
  font-size: 0.82rem;
  color: var(--text-secondary, #94a3b8);
  margin: 0;
}

/* Forms */

.form-row {
  display: flex;
  gap: 12px;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.form-group label {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--text-primary, #94a3b8);
}

.form-group input,
.form-group textarea,
.setting-select {
  background: var(--input-bg, rgba(0, 0, 0, 0.25));
  border: 1px solid var(--input-border, #28334a);
  border-radius: 8px;
  padding: 9px 12px;
  color: var(--text-primary, #fff);
  font-size: 0.88rem;
  outline: none;
  transition: border-color 0.15s ease;
}

.form-group input:focus,
.form-group textarea:focus,
.setting-select:focus {
  border-color: var(--border-focus, #3b82f6);
}

/* Buttons */
.btn-primary {
  background: var(--color-primary, #2563eb);
  color: white;
  border: none;
  padding: 9px 18px;
  border-radius: 8px;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease;
}

.btn-primary:hover {
  background: var(--color-primary-hover, #1d4ed8);
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-secondary {
  background: var(--bg-subtle, rgba(255, 255, 255, 0.08));
  border: 1px solid var(--border, #374151);
  color: var(--text-primary, #e2e8f0);
  padding: 8px 14px;
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-secondary:hover:not(:disabled) {
  background: var(--bg-elevated, rgba(255, 255, 255, 0.15));
  border-color: var(--border-focus, #4b5563);
  color: var(--text-primary);
}

.btn-secondary.danger:hover {
  border-color: var(--color-danger, #ef4444);
  color: var(--color-danger, #f87171);
}

/* Optional Billing */

/* Studio & Preferences Sections */
.settings-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.06));
}

.section-label {
  font-size: 0.94rem;
  font-weight: 600;
  color: var(--text-primary, #fff);
  margin: 0;
}

.section-desc {
  font-size: 0.82rem;
  color: var(--text-secondary, #94a3b8);
  margin: 0;
}

.theme-choice-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: 12px;
}

.theme-choice-card {
  background: var(--bg-subtle, rgba(0, 0, 0, 0.2));
  border: 1px solid var(--border, #28334a);
  border-radius: 10px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  cursor: pointer;
  color: var(--text-primary);
  transition: all 0.15s ease;
}

.theme-choice-card.selected {
  border-color: var(--color-primary, #3b82f6);
  background: var(--color-primary-light, rgba(59, 130, 246, 0.08));
}

.theme-preview {
  height: 50px;
  border-radius: 6px;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.system-preview {
  background: linear-gradient(135deg, #0f172a 50%, #f8fafc 50%);
}

.system-preview .preview-header {
  background: linear-gradient(90deg, rgba(255, 255, 255, 0.4) 50%, rgba(0, 0, 0, 0.2) 50%);
  border-radius: 2px;
  height: 8px;
}

.system-preview .preview-line {
  background: linear-gradient(90deg, rgba(255, 255, 255, 0.25) 50%, rgba(0, 0, 0, 0.15) 50%);
}

.dark-preview {
  background: #0f172a;
}

.light-preview {
  background: #f8fafc;
}

.parchment-preview {
  background: #f4ede0;
}

.parchment-preview .preview-header {
  background: rgba(124, 74, 30, 0.25);
  border-radius: 2px;
  height: 8px;
}

.parchment-preview .preview-line {
  background: rgba(124, 74, 30, 0.18);
}

.contrast-preview {
  background: #000000;
  border: 1px solid #ffffff;
}

.contrast-preview .preview-header {
  background: #38bdf8;
  border-radius: 2px;
  height: 8px;
}

.contrast-preview .preview-line {
  background: #ffffff;
}

.preview-header {
  height: 8px;
  background: rgba(255, 255, 255, 0.2);
  border-radius: 2px;
}

.light-preview .preview-header {
  background: rgba(0, 0, 0, 0.15);
}

.preview-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.preview-line {
  height: 6px;
  border-radius: 2px;
  background: rgba(255, 255, 255, 0.1);
}

.light-preview .preview-line {
  background: rgba(0, 0, 0, 0.1);
}

.w-full { width: 100%; }
.w-2-3 { width: 66%; }

.theme-choice-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--text-primary);
}

.choice-icon {
  width: 16px;
  height: 16px;
}

.setting-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.setting-item-label {
  font-size: 0.88rem;
  font-weight: 500;
  color: var(--text-primary, #e2e8f0);
}

.setting-item-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}

.setting-item-hint {
  font-size: 0.78rem;
  color: var(--text-secondary, #94a3b8);
}

.bpm-slider-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.bpm-slider {
  width: 140px;
  accent-color: var(--color-primary, #3b82f6);
}

.bpm-number {
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--text-primary);
  min-width: 60px;
}

.toggle-switch {
  position: relative;
  display: inline-block;
  width: 44px;
  min-width: 44px;
  height: 24px;
  flex-shrink: 0;
}

.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}

.toggle-switch input:disabled + .toggle-slider {
  opacity: 0.5;
  cursor: not-allowed;
}

.toggle-slider {
  position: absolute;
  cursor: pointer;
  inset: 0;
  background-color: var(--input-border, #334155);
  transition: 0.2s;
  border-radius: 24px;
}

.toggle-slider:before {
  position: absolute;
  content: "";
  height: 18px;
  width: 18px;
  left: 3px;
  bottom: 3px;
  background-color: white;
  transition: 0.2s;
  border-radius: 50%;
}

input:checked + .toggle-slider {
  background-color: var(--color-primary, #2563eb);
}

input:checked + .toggle-slider:before {
  transform: translateX(20px);
}

/* Footer */
.settings-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  border-top: 1px solid var(--border, #28334a);
  background: var(--bg-subtle, rgba(0, 0, 0, 0.15));
}

.auto-save-hint {
  font-size: 0.78rem;
  color: var(--text-muted, #94a3b8);
}

.settings-done-btn {
  background: var(--color-primary, #2563eb);
  color: white;
  border: none;
  padding: 8px 20px;
  border-radius: 8px;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease;
}

.settings-done-btn:hover {
  background: var(--color-primary-hover, #1d4ed8);
}

/* Responsive Modal Styles (Mobile & Tablet) */
@media (max-width: 640px) {
  .settings-modal-backdrop {
    padding: 0;
    align-items: stretch;
  }

  .settings-modal-card {
    width: 100%;
    height: 100%;
    max-height: 100dvh;
    border-radius: 0;
    border: none;
    box-shadow: none;
    padding-top: env(safe-area-inset-top, 0);
  }

  .settings-header {
    padding: 12px 16px;
    flex-shrink: 0;
  }

  .settings-icon-wrapper {
    width: 34px;
    height: 34px;
  }

  .settings-icon {
    width: 18px;
    height: 18px;
  }

  .settings-title {
    font-size: 1.05rem;
  }

  .settings-subtitle {
    display: none;
  }

  .settings-body {
    padding: 16px 14px;
    flex: 1;
    overflow-y: auto;
    -webkit-overflow-scrolling: touch;
  }

  .form-row {
    flex-direction: column;
    gap: 12px;
  }

  .settings-footer {
    padding: 12px 16px;
    padding-bottom: max(env(safe-area-inset-bottom, 0px), 14px);
    flex-shrink: 0;
  }

  .settings-done-btn {
    min-height: 42px;
    padding: 8px 22px;
  }

  .btn-primary,
  .btn-secondary {
    width: 100%;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .theme-choice-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
  }

  .theme-choice-card {
    padding: 8px;
  }

  .theme-preview {
    height: 46px;
  }
}

@media (min-width: 641px) and (max-width: 840px) {
  .settings-modal-card {
    max-width: min(680px, calc(100vw - 32px));
    max-height: 88vh;
  }

  .theme-choice-grid {
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
  }
}
</style>
