<script setup lang="ts">
import { ref, computed, onMounted, watch, defineAsyncComponent } from 'vue'
import { preferences, applyTheme } from './composables/useSettings'
import { isMobileImmersiveMode, mobileWorkspaceTab } from './composables/useNativePlatform'
import ToastNotification from './components/ToastNotification.vue'
import DashboardView from './views/DashboardView.vue'
import MobileNavBar from './components/mobile/MobileNavBar.vue'
import { t } from './i18n'
import { useBack } from './device/back'

const SettingsModal = defineAsyncComponent(() => import('./components/SettingsModal.vue'))

const isSettingsOpen = ref(false)
const mobileActiveTab = ref<'library' | 'create' | 'settings'>('library')
const showMobileNav = computed(() => !isMobileImmersiveMode.value)

useBack(() => {
  if (!isSettingsOpen.value) return false
  isSettingsOpen.value = false
  return true
})

const closeScore = () => {
  isMobileImmersiveMode.value = false
  window.dispatchEvent(new CustomEvent('notesight:close-score'))
}

const handleMobileTab = (tab: 'library' | 'create' | 'settings') => {
  mobileActiveTab.value = tab
  if (tab === 'settings') {
    isSettingsOpen.value = true
  } else {
    mobileWorkspaceTab.value = tab
    closeScore()
  }
}

watch(mobileWorkspaceTab, (newTab) => {
  if (!isSettingsOpen.value) {
    mobileActiveTab.value = newTab
  }
})

watch(isSettingsOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
  if (!open && mobileActiveTab.value === 'settings') {
    mobileActiveTab.value = mobileWorkspaceTab.value
  }
})

onMounted(() => applyTheme(preferences.value.theme))
</script>

<template>
  <div class="app-layout" :class="{ 'is-mobile-immersive': isMobileImmersiveMode, 'has-mobile-nav': showMobileNav }">
    <header v-if="!isMobileImmersiveMode" class="app-header">
      <div class="header-content">
        <a href="/" class="brand-link" @click.prevent="closeScore">
          <div class="logo">
            <img src="/favicon.svg" alt="NoteSight Logo" class="brand-icon" width="36" height="36" />
            <div class="brand-text">
              <span class="brand-name">Note<span class="brand-name-accent">Sight</span></span>
              <span class="tagline">{{ t('nav.tagline') }}</span>
            </div>
          </div>
        </a>

        <div class="header-actions">
          <button class="settings-btn" @click="isSettingsOpen = true" :title="t('settings.title')">
            <svg class="settings-btn-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="3"></circle>
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
            <span class="settings-btn-text">{{ t('nav.settings') }}</span>
          </button>
        </div>
      </div>
    </header>

    <main class="main-content">
      <DashboardView />
    </main>

    <SettingsModal :is-open="isSettingsOpen" @close="isSettingsOpen = false" />
    <ToastNotification />
    <MobileNavBar v-if="showMobileNav" :active-tab="mobileActiveTab" @select-tab="handleMobileTab" />
  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg-canvas, #faf8f5);
  color: var(--text-primary, #121624);
}

.app-header {
  min-height: var(--app-header-height, 65px);
  background: var(--bg-glass-heavy, var(--bg-card));
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  color: var(--text-primary, #ffffff);
  padding: calc(12px + var(--sat, 0px)) 28px 12px;
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.08));
  box-shadow: var(--shadow-sm, 0 4px 20px rgba(0, 0, 0, 0.2));
  transition: background-color 0.25s ease, border-color 0.25s ease;
  position: sticky;
  top: 0;
  z-index: 100;
  box-sizing: border-box;
}

.header-content {
  max-width: 1200px;
  margin: 0 auto;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}

.brand-link {
  text-decoration: none;
  color: inherit;
  display: inline-flex;
  cursor: pointer;
  transition: opacity 0.2s ease;
}

.brand-link:hover {
  opacity: 0.9;
}

.logo {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-icon {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(79, 70, 229, 0.35);
}

.brand-text {
  display: flex;
  flex-direction: column;
}

.brand-name {
  font-size: 1.35rem;
  font-weight: 700;
  letter-spacing: -0.5px;
  color: var(--text-primary, #ffffff);
  line-height: 1.15;
}

.brand-name-accent {
  color: var(--color-accent, #22d3ee);
  background: linear-gradient(135deg, var(--color-primary, #818cf8) 0%, var(--color-accent, #22d3ee) 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}

.tagline {
  margin: 1px 0 0 0;
  color: var(--text-secondary, #94a3b8);
  font-size: 0.76rem;
  letter-spacing: 0.2px;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.settings-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: var(--bg-subtle, rgba(255, 255, 255, 0.08));
  border: 1px solid var(--border, rgba(255, 255, 255, 0.16));
  color: var(--text-primary, #f1f5f9);
  padding: 6px 14px;
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s ease;
  min-height: 40px;
}

.settings-btn:hover {
  background: var(--bg-hover, rgba(255, 255, 255, 0.15));
  border-color: var(--color-primary, rgba(255, 255, 255, 0.3));
  transform: translateY(-1px);
}

.settings-btn-icon {
  width: 16px;
  height: 16px;
  stroke-width: 2.2;
  color: var(--color-primary, #818cf8);
}

.settings-btn-text {
  font-size: 0.8rem;
  letter-spacing: 0.2px;
}

.main-content {
  max-width: 1200px;
  margin: 24px auto;
  padding: 0 20px;
  width: 100%;
  flex: 1;
}

.main-content:has(.is-wide-canvas) {
  max-width: 1720px;
  padding: 0 16px;
  margin: 12px auto;
}

.main-content:has(.is-studio-active) {
  max-width: 100%;
  padding: 0 8px;
  margin: 0 auto;
}

.app-layout.is-mobile-immersive .main-content {
  margin: 0;
  padding: 0;
  max-width: 100%;
}

@media (max-width: 768px) {
  .app-layout.has-mobile-nav {
    padding-bottom: calc(var(--mobile-nav-height, 60px) + var(--sab, 0px) + 12px);
  }
  .tagline {
    display: none;
  }
  .app-header {
    padding: calc(8px + var(--sat, 0px)) 14px 8px;
  }
  .header-content {
    flex-direction: row;
    flex-wrap: nowrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
  }
  .brand-icon {
    width: 32px;
    height: 32px;
  }
  .brand-name {
    font-size: 1.15rem;
  }
  .header-actions {
    width: auto;
    flex-wrap: nowrap;
    justify-content: flex-end;
    gap: 6px;
  }
  .settings-btn {
    width: 40px;
    height: 40px;
    padding: 0;
    border-radius: 50%;
  }
  .settings-btn-text {
    display: none;
  }
  .main-content {
    padding: 0 12px;
    margin: 12px auto;
  }
}

@media (max-width: 640px) {
  .app-layout.has-mobile-nav .settings-btn {
    display: none;
  }
  .header-actions {
    gap: 4px;
  }
}
</style>
