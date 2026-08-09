import React, { createContext, useContext, useState, useCallback, useEffect, ReactNode } from 'react'
import en from './en.json'
import zhCN from './zh-CN.json'

export type Locale = 'zh-CN' | 'en-US'
export type TranslationFunction = (key: string, params?: Record<string, string | number>) => string

export const translations: Record<Locale, Record<string, string>> = {
  'zh-CN': zhCN,
  'en-US': en,
}

export const STORAGE_KEY = 'researchtrace.locale'
export const DEFAULT_LOCALE: Locale = 'zh-CN'

const HTML_LANG: Record<Locale, string> = {
  'zh-CN': 'zh-CN',
  'en-US': 'en',
}

export function normalizeLocale(value: unknown): Locale {
  if (value === 'zh-CN') return 'zh-CN'
  if (value === 'en-US' || value === 'en') return 'en-US'
  return DEFAULT_LOCALE
}

// Module-level state for backward-compatible t() usage outside React
export function readStoredLocale(): Locale {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    const normalized = normalizeLocale(stored)
    if (stored !== null && stored !== normalized) {
      localStorage.setItem(STORAGE_KEY, normalized)
    }
    return normalized
  } catch {
    return DEFAULT_LOCALE
  }
}

let moduleLocale = readStoredLocale()
let listeners: Array<() => void> = []

function notifyListeners() {
  listeners.forEach(fn => fn())
}

function getNestedValue(obj: Record<string, any>, key: string): string | undefined {
  // Try flat key first (e.g., "log.lineCount" as a single key)
  if (key in obj && typeof obj[key] === 'string') return obj[key]
  // Try nested traversal (e.g., {log: {lineCount: "..."}})
  const parts = key.split('.')
  let current: any = obj
  for (const part of parts) {
    if (current == null || typeof current !== 'object') return undefined
    current = current[part]
  }
  return typeof current === 'string' ? current : undefined
}

function interpolate(template: string, params?: Record<string, string | number>): string {
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (_, key: string) => {
    return params[key] !== undefined ? String(params[key]) : `{${key}}`
  })
}

function translate(locale: Locale, key: string, params?: Record<string, string | number>): string {
  const dict = translations[locale]
  const template = getNestedValue(dict, key)
    ?? getNestedValue(translations['en-US'], key)
    ?? getNestedValue(translations[DEFAULT_LOCALE], key)
    ?? key
  return interpolate(template, params)
}

// Backward-compatible standalone t() function
export function t(key: string, params?: Record<string, string | number>): string {
  return translate(moduleLocale, key, params)
}

export function getLocale(): Locale {
  return moduleLocale
}

export function setLocale(locale: Locale): void {
  moduleLocale = locale
  try {
    localStorage.setItem(STORAGE_KEY, locale)
  } catch {
    // localStorage may not be available
  }
  document.documentElement.lang = HTML_LANG[locale]
  notifyListeners()
}

// Initialize document lang
document.documentElement.lang = HTML_LANG[moduleLocale]

type DateValue = Date | string | number

export function formatDate(value: DateValue, locale: Locale = moduleLocale): string {
  return new Intl.DateTimeFormat(locale, { year: 'numeric', month: '2-digit', day: '2-digit' })
    .format(new Date(value))
}

export function formatDateTime(value: DateValue, locale: Locale = moduleLocale): string {
  return new Intl.DateTimeFormat(locale, {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(new Date(value))
}

export function formatNumber(value: number, locale: Locale = moduleLocale): string {
  return new Intl.NumberFormat(locale).format(value)
}

const STATUS_KEYS = new Set([
  'succeeded', 'failed', 'running', 'pending', 'cancelled', 'unknown', 'interrupted', 'abandoned',
  'clean', 'sensitive', 'blocked', 'verified', 'invalid', 'unreadable',
  'open', 'closed',
])

const CHANGE_TYPE_KEYS = new Set([
  'same', 'changed', 'added', 'removed', 'created', 'modified', 'deleted',
  'left_only', 'right_only', 'left-only', 'right-only', 'aligned',
])

const NOTE_KIND_KEYS = new Set([
  'observation', 'conclusion', 'failure_reason', 'next_step', 'general',
])

const PRIVACY_VALUE_KEYS = new Set([
  'public', 'research', 'text_scan', 'source', 'sensitive', 'unknown',
  'copy_verbatim', 'copy_redacted', 'metadata_only', 'block',
  'clean', 'secrets_found', 'too_large', 'read_error', 'binary',
  'unsupported', 'not_scanned', 'scanned',
])

function formatKnownValue(prefix: string, values: Set<string>, value: string, translator: TranslationFunction): string {
  if (!values.has(value)) return value
  const normalized = value.replace(/-/g, '_')
  const key = `${prefix}.${normalized}`
  const translated = translator(key)
  return translated === key ? value : translated
}

export function formatStatus(value: string, translator: TranslationFunction): string {
  return formatKnownValue('status', STATUS_KEYS, value, translator)
}

export function formatChangeType(value: string, translator: TranslationFunction): string {
  return formatKnownValue('changeType', CHANGE_TYPE_KEYS, value, translator)
}

export function formatNoteKind(value: string, translator: TranslationFunction): string {
  return formatKnownValue('noteKind', NOTE_KIND_KEYS, value, translator)
}

export function formatPrivacyValue(value: string, translator: TranslationFunction): string {
  return formatKnownValue('privacyValue', PRIVACY_VALUE_KEYS, value, translator)
}

// --- React Context ---

interface I18nContextValue {
  locale: Locale
  setLocale: (locale: Locale) => void
  t: TranslationFunction
}

const I18nContext = createContext<I18nContextValue>({
  locale: DEFAULT_LOCALE,
  setLocale,
  t: (key: string, params?: Record<string, string | number>) => translate(DEFAULT_LOCALE, key, params),
})

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(moduleLocale)

  const handleSetLocale = useCallback((newLocale: Locale) => {
    setLocale(newLocale)
    setLocaleState(newLocale)
  }, [])

  const translateKey = useCallback((key: string, params?: Record<string, string | number>) => {
    return translate(locale, key, params)
  }, [locale])

  // Sync with module-level state changes (from standalone setLocale calls)
  useEffect(() => {
    const handler = () => {
      setLocaleState(moduleLocale)
    }
    listeners.push(handler)
    return () => {
      listeners = listeners.filter(fn => fn !== handler)
    }
  }, [])

  const value: I18nContextValue = {
    locale,
    setLocale: handleSetLocale,
    t: translateKey,
  }

  return React.createElement(I18nContext.Provider, { value }, children)
}

export function useTranslation() {
  return useContext(I18nContext)
}

export { I18nContext }
