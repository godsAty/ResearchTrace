import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Doctor } from '../pages/Doctor'

vi.mock('../api/client', () => ({
  api: {
    getDoctor: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetDoctor = api.getDoctor as ReturnType<typeof vi.fn>

const healthyResponse = {
  schema_version: 1,
  generated_at: '2024-01-15T10:00:00Z',
  overall_status: 'healthy',
  checks: [
    { code: 'database', status: 'ok', message: 'Database accessible' },
    { code: 'object_store', status: 'ok', message: '50 objects stored' },
  ],
  warnings: [],
}

const warningResponse = {
  schema_version: 1,
  generated_at: '2024-01-15T10:00:00Z',
  overall_status: 'degraded',
  checks: [
    { code: 'database', status: 'ok', message: 'Database accessible' },
    { code: 'stale_runs', status: 'warning', message: '2 stale running records' },
  ],
  warnings: ['2 stale running records'],
}

const errorResponse = {
  schema_version: 1,
  generated_at: '2024-01-15T10:00:00Z',
  overall_status: 'unhealthy',
  checks: [
    { code: 'database', status: 'error', message: 'Database locked' },
    { code: 'missing_objects', status: 'warning', message: '3 missing objects', repairable: true },
  ],
  warnings: ['Database locked', '3 missing objects'],
}

describe('Doctor', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetDoctor.mockResolvedValue(healthyResponse)
  })

  it('shows loading state', () => {
    mockGetDoctor.mockReturnValue(new Promise(() => {}))
    render(<Doctor />)
    expect(screen.getByText(/running diagnostics/i)).toBeInTheDocument()
  })

  it('shows healthy status', async () => {
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByText(/healthy/i)).toBeInTheDocument()
    })
  })

  it('shows check items', async () => {
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getAllByText(/database/i).length).toBeGreaterThan(0)
    })
    expect(screen.getAllByText(/object store/i).length).toBeGreaterThan(0)
  })

  it('shows warning status', async () => {
    mockGetDoctor.mockResolvedValue(warningResponse)
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByText(/degraded/i)).toBeInTheDocument()
    })
  })

  it('shows warning messages', async () => {
    mockGetDoctor.mockResolvedValue(warningResponse)
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getAllByText(/stale running records/i).length).toBeGreaterThan(0)
    })
  })

  it('shows error state on API failure', async () => {
    mockGetDoctor.mockRejectedValue(new Error('API error'))
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByText(/error running diagnostics/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument()
  })

  it('shows unhealthy status with repairable items', async () => {
    mockGetDoctor.mockResolvedValue(errorResponse)
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByText(/unhealthy/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /repair/i })).toBeInTheDocument()
  })

  it('shows refresh button', async () => {
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /refresh/i })).toBeInTheDocument()
    })
  })

  it('calls refresh on button click', async () => {
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /refresh/i })).toBeInTheDocument()
    })
    await userEvent.click(screen.getByRole('button', { name: /refresh/i }))
    expect(mockGetDoctor).toHaveBeenCalledTimes(2)
  })

  it('does not show database path', async () => {
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByText(/healthy/i)).toBeInTheDocument()
    })
    // Should not contain absolute database paths
    const content = document.body.textContent || ''
    expect(content).not.toMatch(/C:\\/)
    expect(content).not.toMatch(/\.researchtrace/)
  })

  it('does not show traceback', async () => {
    render(<Doctor />)
    await waitFor(() => {
      expect(screen.getByText(/healthy/i)).toBeInTheDocument()
    })
    const content = document.body.textContent || ''
    expect(content).not.toMatch(/Traceback/)
  })
})
