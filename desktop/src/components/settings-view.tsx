import { Monitor, Moon, Sun } from 'lucide-react'
import { useThemeStore, type ThemePreference } from '../lib/theme-store'
import { Button } from './ui/button'

const themes: Array<{ value: ThemePreference; label: string; icon: typeof Sun }> = [
  { value: 'system', label: 'System', icon: Monitor },
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
]

export function SettingsView() {
  const theme = useThemeStore((state) => state.theme)
  const setTheme = useThemeStore((state) => state.setTheme)

  return (
    <div className="page-stack">
      <article className="panel">
        <div className="panel-heading">
          <div>
            <h3>Appearance</h3>
            <p>Theme preference is stored locally on this device.</p>
          </div>
        </div>
        <div className="theme-options" role="group" aria-label="Theme preference">
          {themes.map(({ value, label, icon: Icon }) => (
            <Button
              key={value}
              variant={theme === value ? 'primary' : 'outline'}
              onClick={() => setTheme(value)}
              aria-pressed={theme === value}
            >
              <Icon size={16} aria-hidden="true" />
              {label}
            </Button>
          ))}
        </div>
      </article>
      <article className="panel">
        <div className="panel-heading">
          <div>
            <h3>Storage and privacy</h3>
            <p>OMNORA keeps project metadata and analysis in local storage.</p>
          </div>
        </div>
        <p className="settings-note">
          OMNORA does not require a cloud account. Analysis is read-only and only
          runs for the project paths you choose.
        </p>
      </article>
    </div>
  )
}
