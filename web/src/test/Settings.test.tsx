import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen } from '@testing-library/react'
import { Settings } from '../pages/Settings'
import { render } from './render'

vi.mock('../api/client', () => ({
  api: {
    getSettings: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetSettings = api.getSettings as ReturnType<typeof vi.fn>
const projectSettings = {
  project_name: 'test-project',
  project_root: '<PROJECT_ROOT>',
  ignore_patterns: ['.git/**'],
  artifact_max_bytes: 26_214_400,
  redact_logs: true,
  language: 'en',
  host: '127.0.0.1',
  port: 0,
}

describe('Settings language semantics', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetSettings.mockResolvedValue(projectSettings)
  })

  it.each([
    ['zh-CN' as const, '配置语言:'],
    ['en-US' as const, 'Configured Language:'],
  ])('identifies the project configuration value separately from the %s UI locale', async (locale, label) => {
    render(<Settings />, { locale })
    expect(await screen.findByText(label)).toBeInTheDocument()
    expect(screen.getByText(projectSettings.language)).toBeInTheDocument()
    expect(mockGetSettings).toHaveBeenCalledOnce()
  })
})
