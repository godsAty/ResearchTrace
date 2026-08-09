import { Globe } from 'lucide-react'
import { useTranslation } from '../i18n'

export function LanguageSwitcher() {
  const { locale, setLocale, t } = useTranslation()

  const cycle = () => {
    const next = locale === 'en-US' ? 'zh-CN' : 'en-US'
    setLocale(next)
  }

  const isEnglish = locale === 'en-US'
  const langLabel = isEnglish ? 'EN' : '中文'

  return (
    <button
      onClick={cycle}
      className="btn"
      aria-label={isEnglish ? t('language.switchToChinese') : t('language.switchToEnglish')}
      title={isEnglish ? t('language.currentEnglish') : t('language.currentChinese')}
      style={{ padding: '0.35rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}
    >
      <Globe size={16} />
      <span style={{ fontSize: '0.75rem', fontWeight: 500 }}>{langLabel}</span>
    </button>
  )
}
