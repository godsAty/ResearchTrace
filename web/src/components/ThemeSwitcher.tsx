import { useState, useEffect } from 'react'
import { Moon, Sun, Monitor } from 'lucide-react'
import { useTranslation } from '../i18n'

type Theme = 'light' | 'dark' | 'system'

export function ThemeSwitcher() {
  const { t } = useTranslation()
  const [theme, setTheme] = useState<Theme>(() => {
    return (localStorage.getItem('rtrace-theme') as Theme) || 'system'
  })

  useEffect(() => {
    const applyTheme = (t: Theme) => {
      if (t === 'system') {
        const prefersDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
        document.documentElement.setAttribute('data-theme', prefersDark ? 'dark' : 'light')
      } else {
        document.documentElement.setAttribute('data-theme', t)
      }
    }
    applyTheme(theme)
    localStorage.setItem('rtrace-theme', theme)
  }, [theme])

  const cycle = () => {
    const order: Theme[] = ['light', 'dark', 'system']
    const idx = order.indexOf(theme)
    setTheme(order[(idx + 1) % order.length])
  }

  const Icon = theme === 'dark' ? Moon : theme === 'light' ? Sun : Monitor

  return (
    <button
      onClick={cycle}
      className="btn"
      title={`${t('settings.theme')}: ${t(`theme.${theme}`)}`}
      aria-label={`${t('settings.theme')}: ${t(`theme.${theme}`)}`}
      style={{ padding: '0.35rem' }}
    >
      <Icon size={16} />
    </button>
  )
}
