import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Compare } from '../pages/Compare'

vi.mock('../api/client', () => ({
  api: {
    getRuns: vi.fn(),
    compareRuns: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetRuns = api.getRuns as ReturnType<typeof vi.fn>
const mockCompareRuns = api.compareRuns as ReturnType<typeof vi.fn>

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
  git: null,
  environment: null,
  metrics: [],
  artifacts: [],
  file_changes: [],
  notes: [],
  tags: [],
}

const mockCompareResponse = {
  runs: [mockRun, { ...mockRun, id: 'test-run-87654321', exit_code: 1 }],
  comparison: {
    schema_version: 3,
    command_diff: { status: 'same', left: {}, right: {}, details: 'Commands identical' },
    git_diff: { status: 'same', left: {}, right: {}, details: null },
    environment_diff: { status: 'same', left: {}, right: {} },
    resource_diff: { status: 'same', left: {}, right: {} },
    scalar_metric_diff: [],
    series_diff: [],
    conflict_diff: [],
    file_diff: [],
    artifact_diff: [],
    privacy_diff: [],
    notes_tags_diff: [],
    lineage_diff: { status: 'same', left: [] },
    research_decision_diff: [],
    warnings: [],
  },
}

describe('Compare', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetRuns.mockResolvedValue({ runs: [mockRun], total: 1, limit: 100, offset: 0 })
  })

  it('shows empty state when no runs selected', async () => {
    render(<Compare />)
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /select.*runs/i })).toBeInTheDocument()
    })
  })

  it('adds run ID', async () => {
    render(<Compare />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/enter run id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/enter run id/i)
    await userEvent.type(input, 'test-run-12345678')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    expect(screen.getByText(/selected/i)).toBeInTheDocument()
  })

  it('shows comparison results', async () => {
    mockCompareRuns.mockResolvedValue(mockCompareResponse)
    render(<Compare />)

    await waitFor(() => {
      expect(screen.getByPlaceholderText(/enter run id/i)).toBeInTheDocument()
    })

    // Add two runs
    const input = screen.getByPlaceholderText(/enter run id/i)
    await userEvent.type(input, 'test-run-12345678')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    await userEvent.type(input, 'test-run-87654321')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))

    await waitFor(() => {
      expect(screen.getByText(/structured comparison/i)).toBeInTheDocument()
    })
  })

  it('shows swap button', async () => {
    render(<Compare />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/enter run id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/enter run id/i)
    await userEvent.type(input, 'run1')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    await userEvent.type(input, 'run2')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    expect(screen.getByRole('button', { name: /swap/i })).toBeInTheDocument()
  })

  it('shows hide same checkbox', async () => {
    render(<Compare />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/enter run id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/enter run id/i)
    await userEvent.type(input, 'run1')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    await userEvent.type(input, 'run2')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    expect(screen.getByText(/hide same/i)).toBeInTheDocument()
  })

  it('handles API error', async () => {
    mockCompareRuns.mockRejectedValue(new Error('Compare failed'))
    render(<Compare />)

    await waitFor(() => {
      expect(screen.getByPlaceholderText(/enter run id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/enter run id/i)
    await userEvent.type(input, 'run1')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))
    await userEvent.type(input, 'run2')
    await userEvent.click(screen.getByRole('button', { name: /add run/i }))

    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
