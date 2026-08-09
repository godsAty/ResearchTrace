import '@testing-library/jest-dom'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
import { DEFAULT_LOCALE, setLocale } from '../i18n'

// Cleanup after each test
afterEach(() => {
  cleanup()
  vi.clearAllMocks()
  vi.useRealTimers()
  setLocale(DEFAULT_LOCALE)
  localStorage.clear()
  document.documentElement.lang = 'zh-CN'
})
