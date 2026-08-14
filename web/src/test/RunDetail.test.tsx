import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Routes, Route } from 'react-router-dom'
import { RunDetail } from '../pages/RunDetail'

vi.mock('../api/client', () => ({
  api: {
    getRun: vi.fn(),
    getRunLogs: vi.fn(),
    addNote: vi.fn(),
    deleteNote: vi.fn(),
    addTag: vi.fn(),
    removeTag: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetRun = api.getRun as ReturnType<typeof vi.fn>
const mockGetRunLogs = api.getRunLogs as ReturnType<typeof vi.fn>

const mockRun = {
  id: 'test-run-12345678',
  name: 'test-run',
  status: 'succeeded',
  command_json: '["python", "train.py"]',
  display_command: 'python train.py',
  cwd: '/tmp/test',
  started_at: '2024-01-15T10:00:00Z',
  finished_at: '2024-01-15T10:05:00Z',
  duration_ms: 300000,
  exit_code: 0,
  parent_run_id: null,
  replay_of_run_id: null,
  resource_summary: null,
  capture_warnings: [],
  git: {
    branch: 'main',
    commit_sha: 'abc123def456',
    commit_subject: 'Test commit',
    repository_dirty: false,
    remote_url_redacted: null,
  },
  environment: {
    python_version: '3.13.2',
    platform: 'win32',
    architecture: 'AMD64',
    hostname_hash: null,
    installed_packages: null,
    hardware: null,
    gpu: null,
  },
  metrics: [],
  artifacts: [],
  file_changes: [],
  notes: [],
  tags: [],
  phase: 'completed',
  owner_pid: null,
  metric_series: [],
}

const mockLogs = {
  run_id: 'test-run-12345678',
  stream: 'stdout',
  lines: ['line 1', 'line 2', 'line 3'],
  matches: [],
  offset: 0,
  limit: 1000,
  returned: 3,
  total_lines: 3,
  has_more: false,
  next_offset: 3,
  writing: false,
  finalized: true,
  source: 'object_store',
  warnings: [],
}

function renderWithRoute(
  ui: React.ReactNode,
  route = '/runs/test-run-12345678',
  locale: 'zh-CN' | 'en-US' = 'en-US',
) {
  return render(
    <Routes>
      <Route path="/runs/:runId" element={ui} />
    </Routes>,
    { initialEntries: [route], locale }
  )
}

describe('RunDetail', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetRun.mockResolvedValue(mockRun)
    mockGetRunLogs.mockResolvedValue(mockLogs)
  })

  it('shows loading state', () => {
    mockGetRun.mockReturnValue(new Promise(() => {}))
    renderWithRoute(<RunDetail />)
    expect(screen.getByText(/loading/i)).toBeInTheDocument()
  })

  it('shows error state', async () => {
    mockGetRun.mockRejectedValue(new Error('Run not found'))
    renderWithRoute(<RunDetail />)
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })

  it('renders run summary', async () => {
    renderWithRoute(<RunDetail />)
    await waitFor(() => {
      expect(screen.getByText('test-run')).toBeInTheDocument()
    })
    expect(screen.getByText(/python train.py/)).toBeInTheDocument()
  })

  it('localizes the summary tab in Chinese without exposing the translation key', async () => {
    renderWithRoute(<RunDetail />, '/runs/test-run-12345678', 'zh-CN')
    await waitFor(() => {
      expect(screen.getByText('test-run')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: '摘要' })).toBeInTheDocument()
    expect(screen.queryByText('run.summary')).not.toBeInTheDocument()
  })

  it('switches between tabs', async () => {
    renderWithRoute(<RunDetail />)
    await waitFor(() => {
      expect(screen.getByText('test-run')).toBeInTheDocument()
    })
    await userEvent.click(screen.getByText(/logs/i))
    expect(mockGetRunLogs).toHaveBeenCalled()
  })

  it('switches between stdout and stderr', async () => {
    renderWithRoute(<RunDetail />)
    await waitFor(() => {
      expect(screen.getByText('test-run')).toBeInTheDocument()
    })
    await userEvent.click(screen.getByText(/logs/i))
    await waitFor(() => {
      expect(mockGetRunLogs).toHaveBeenCalled()
    })
    await userEvent.click(screen.getByText(/stderr/i))
    await waitFor(() => {
      expect(mockGetRunLogs).toHaveBeenCalledWith(
        'test-run-12345678',
        expect.objectContaining({ stream: 'stderr' })
      )
    })
  })

  it('shows 404 for missing run', async () => {
    mockGetRun.mockResolvedValue(null)
    renderWithRoute(<RunDetail />, '/runs/nonexistent')
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
