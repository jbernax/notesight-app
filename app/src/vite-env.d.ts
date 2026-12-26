/// <reference types="vite/client" />

declare module 'vue' {
  interface ComponentCustomProperties {
    $t: (key: string, params?: Record<string, string | number>) => string
  }
}

declare global {
  /** The content of the file SOURCE_ADDRESS, or empty. */
  const __SOURCE_ADDRESS__: string
}

export {}
