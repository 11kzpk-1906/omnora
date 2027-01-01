import { create } from 'zustand'

export type ThemePreference = 'system' | 'light' | 'dark'

const STORAGE_KEY = 'omnora-theme'

function storedTheme(): ThemePreference {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    return stored === 'light' || stored === 'dark' ? stored : 'system'
  } catch {
    return 'system'
  }
}

interface ThemeState {
  theme: ThemePreference
  setTheme: (theme: ThemePreference) => void
  cycleTheme: () => void
}

export const useThemeStore = create<ThemeState>((set, get) => ({
  theme: storedTheme(),
  setTheme: (theme) => {
    try {
      if (theme === 'system') window.localStorage.removeItem(STORAGE_KEY)
      else window.localStorage.setItem(STORAGE_KEY, theme)
    } catch {
      // Storage unavailable; theme still applies for this session.
    }
    set({ theme })
  },
  cycleTheme: () => {
    const current = get().theme
    get().setTheme(current === 'system' ? 'light' : current === 'light' ? 'dark' : 'system')
  },
}))
