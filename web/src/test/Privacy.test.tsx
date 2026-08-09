import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Privacy } from '../pages/Privacy'

vi.mock('../api/client', () => ({
  api: {
    getPrivacySummary: vi.fn(),
    getArtifactPrivacy: vi.fn(),
    scanPrivacy: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetPrivacySummary = api.getPrivacySummary as ReturnType<typeof vi.fn>
const mockGetArtifactPrivacy = api.getArtifactPrivacy as ReturnType<typeof vi.fn>
const mockScanPrivacy = api.scanPrivacy as ReturnType<typeof vi.fn>

const mockPrivacySummary = {
  schema_version: 1,
  total_artifacts: 100,
  by_decision: { copy_verbatim: 60, metadata_only: 30, block: 10 },
  by_risk: { clean: 70, secrets_found: 20, not_scanned: 10 },
  by_run: [],
}

describe('Privacy', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetPrivacySummary.mockResolvedValue(mockPrivacySummary)
  })

  it('shows loading state', () => {
    mockGetPrivacySummary.mockReturnValue(new Promise(() => {}))
    render(<Privacy />)
    expect(screen.getByText(/loading/i)).toBeInTheDocument()
  })

  it('shows privacy summary', async () => {
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByText('100')).toBeInTheDocument()
    })
    expect(screen.getByText(/total artifacts/i)).toBeInTheDocument()
  })

  it('shows scan form', async () => {
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/run id/i)).toBeInTheDocument()
    })
  })

  it('shows explain form', async () => {
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/artifact id/i)).toBeInTheDocument()
    })
  })

  it('shows force rescan checkbox', async () => {
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByText(/force rescan/i)).toBeInTheDocument()
    })
  })

  it('handles scan', async () => {
    mockScanPrivacy.mockResolvedValue({ results: [] })
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/run id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/run id/i)
    await userEvent.type(input, 'test-run-123')
    await userEvent.click(screen.getByRole('button', { name: /scan/i }))

    await waitFor(() => {
      expect(mockScanPrivacy).toHaveBeenCalledWith('test-run-123', false)
    })
  })

  it('handles explain', async () => {
    mockGetArtifactPrivacy.mockResolvedValue({
      id: 'artifact-123',
      original_relative_path: 'test.txt',
      classification: 'text_scan',
      content_risk: 'clean',
      scan_status: 'scanned',
      policy_decision: 'copy_verbatim',
      decision_reason: 'Clean file',
    })
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/artifact id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/artifact id/i)
    await userEvent.type(input, 'artifact-123')
    await userEvent.click(screen.getByRole('button', { name: /explain/i }))

    await waitFor(() => {
      expect(mockGetArtifactPrivacy).toHaveBeenCalledWith('artifact-123')
    })
    expect(await screen.findByText(/Text scan/i)).toBeInTheDocument()
    expect(screen.getAllByText(/Copy verbatim/i)).toHaveLength(2)
    expect(screen.getByText(/Backend-provided explanation: Clean file/i)).toBeInTheDocument()
  })

  it('shows error on scan failure', async () => {
    mockScanPrivacy.mockRejectedValue(new Error('Scan failed'))
    render(<Privacy />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/run id/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/run id/i)
    await userEvent.type(input, 'test-run-123')
    await userEvent.click(screen.getByRole('button', { name: /scan/i }))

    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
