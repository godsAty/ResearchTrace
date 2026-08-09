import { beforeEach, describe, expect, it } from 'vitest'
import userEvent from '@testing-library/user-event'
import { AppShell } from '../components/AppShell'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { render, screen } from '../test/render'
import en from './en.json'
import zhCN from './zh-CN.json'
import {
  DEFAULT_LOCALE,
  formatDate,
  formatDateTime,
  formatChangeType,
  formatNoteKind,
  formatPrivacyValue,
  formatStatus,
  getLocale,
  I18nProvider,
  normalizeLocale,
  readStoredLocale,
  setLocale,
  STORAGE_KEY,
  t,
  translations,
  useTranslation,
} from './index'

beforeEach(() => {
  localStorage.clear()
  setLocale(DEFAULT_LOCALE)
})

describe('i18n locale contract', () => {
  it('default_locale_is_zh_CN', () => {
    expect(DEFAULT_LOCALE).toBe('zh-CN')
    expect(normalizeLocale(null)).toBe('zh-CN')
    expect(getLocale()).toBe('zh-CN')
  })

  it('default_navigation_is_chinese', () => {
    render(<AppShell><div /></AppShell>, { locale: 'zh-CN' })
    expect(screen.getByText(zhCN['nav.dashboard'])).toBeInTheDocument()
  })

  it('switch_to_en_US', async () => {
    render(<LanguageSwitcher />, { locale: 'zh-CN' })
    await userEvent.click(screen.getByRole('button', { name: zhCN['language.switchToEnglish'] }))
    expect(getLocale()).toBe('en-US')
    expect(screen.getByText('EN')).toBeInTheDocument()
  })

  it('switch_back_to_zh_CN', async () => {
    render(<LanguageSwitcher />, { locale: 'en-US' })
    await userEvent.click(screen.getByRole('button', { name: en['language.switchToChinese'] }))
    expect(getLocale()).toBe('zh-CN')
    expect(screen.getByText('中文')).toBeInTheDocument()
  })

  it('locale_is_saved_to_local_storage', () => {
    setLocale('en-US')
    expect(localStorage.getItem(STORAGE_KEY)).toBe('en-US')
  })

  it('legacy_en_is_migrated_to_en_US', () => {
    localStorage.setItem(STORAGE_KEY, 'en')
    expect(readStoredLocale()).toBe('en-US')
    expect(localStorage.getItem(STORAGE_KEY)).toBe('en-US')
  })

  it('saved_en_US_is_restored', () => {
    localStorage.setItem(STORAGE_KEY, 'en-US')
    expect(readStoredLocale()).toBe('en-US')
  })

  it('invalid_locale_falls_back_to_zh_CN', () => {
    for (const invalid of ['garbage', 'english', 'zh', 'en-GB', '']) {
      expect(normalizeLocale(invalid)).toBe('zh-CN')
    }
    localStorage.setItem(STORAGE_KEY, 'garbage')
    expect(readStoredLocale()).toBe('zh-CN')
    expect(localStorage.getItem(STORAGE_KEY)).toBe('zh-CN')
  })

  it('html_lang_is_zh_CN', () => {
    setLocale('zh-CN')
    expect(document.documentElement.lang).toBe('zh-CN')
  })

  it('html_lang_is_en', () => {
    setLocale('en-US')
    expect(document.documentElement.lang).toBe('en')
  })

  it('invalid_stored_locale_sets_zh_CN_html_lang', () => {
    localStorage.setItem(STORAGE_KEY, 'garbage')
    setLocale(readStoredLocale())
    expect(document.documentElement.lang).toBe('zh-CN')
  })

  it('translation_key_sets_match', () => {
    expect(Object.keys(translations['zh-CN']).sort()).toEqual(Object.keys(translations['en-US']).sort())
  })

  it('translation_values_are_non_empty', () => {
    for (const dictionary of Object.values(translations)) {
      expect(Object.values(dictionary).every(value => value.trim().length > 0)).toBe(true)
    }
  })

  it('missing_translation_falls_back_without_undefined', () => {
    setLocale('zh-CN')
    expect(t('missing.test.key')).toBe('missing.test.key')
    expect(t('missing.test.key')).not.toContain('undefined')
  })

  it('language_switcher_has_accessible_name', () => {
    render(<LanguageSwitcher />, { locale: 'zh-CN' })
    expect(screen.getByRole('button', { name: zhCN['language.switchToEnglish'] })).toBeInTheDocument()
  })

  it('known_status_and_change_types_are_localized_without_changing_raw_values', () => {
    const rawStatus = 'succeeded'
    const rawChange = 'left_only'
    setLocale('zh-CN')
    expect(formatStatus(rawStatus, t)).toBe('成功')
    expect(formatChangeType(rawChange, t)).toBe('仅左侧')
    expect(rawStatus).toBe('succeeded')
    expect(rawChange).toBe('left_only')
  })

  it('unknown_status_and_change_types_fall_back_to_raw_values', () => {
    expect(formatStatus('future_status', t)).toBe('future_status')
    expect(formatChangeType('future_change', t)).toBe('future_change')
  })

  it('localizes_note_kinds_and_privacy_values_without_mutating_API_values', () => {
    const noteKind = 'failure_reason'
    const decision = 'copy_redacted'
    setLocale('zh-CN')
    expect(formatNoteKind(noteKind, t)).toBe('失败原因')
    expect(formatPrivacyValue(decision, t)).toBe('脱敏后复制')
    expect(noteKind).toBe('failure_reason')
    expect(decision).toBe('copy_redacted')
  })

  it('unknown_note_and_privacy_values_fall_back_to_raw_values', () => {
    expect(formatNoteKind('future_note_kind', t)).toBe('future_note_kind')
    expect(formatPrivacyValue('future_privacy_value', t)).toBe('future_privacy_value')
  })
})

function DateProbe({ value }: { value: string }) {
  const { locale, setLocale } = useTranslation()
  return (
    <>
      <output>{formatDateTime(value, locale)}</output>
      <button onClick={() => setLocale(locale === 'zh-CN' ? 'en-US' : 'zh-CN')}>toggle</button>
    </>
  )
}

describe('localized formatters', () => {
  it('formats_dates_differently_for_zh_CN_and_en_US_without_mutating_source', () => {
    const source = '2024-01-15T13:45:30Z'
    const before = source
    expect(formatDate(source, 'zh-CN')).toBe(new Intl.DateTimeFormat('zh-CN', {
      year: 'numeric', month: '2-digit', day: '2-digit',
    }).format(new Date(source)))
    expect(formatDate(source, 'zh-CN')).not.toBe(formatDate(source, 'en-US'))
    expect(source).toBe(before)
  })

  it('updates_date_text_after_language_switch', async () => {
    const source = '2024-01-15T13:45:30Z'
    render(<I18nProvider><DateProbe value={source} /></I18nProvider>, { locale: 'zh-CN' })
    const initial = screen.getByRole('status').textContent
    await userEvent.click(screen.getByRole('button', { name: 'toggle' }))
    expect(screen.getByRole('status').textContent).not.toBe(initial)
  })
})
