import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Storage } from '../pages/Storage'

vi.mock('../api/client', () => ({
  api: {
    getStorageStats: vi.fn(),
    runGcDryRun: vi.fn(),
    runGc: vi.fn(),
    runVacuum: vi.fn(),
    getOrphans: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetStorageStats = api.getStorageStats as ReturnType<typeof vi.fn>
const mockRunGcDryRun = api.runGcDryRun as ReturnType<typeof vi.fn>
const mockRunGc = api.runGc as ReturnType<typeof vi.fn>
const mockGetOrphans = api.getOrphans as ReturnType<typeof vi.fn>

const mockStorageStats = {
  schema_version: 1,
  generated_at: '2024-01-15T10:00:00Z',
  project_root: '/tmp/test',
  project_name: 'test-project',
  db_path: '/tmp/test/.researchtrace/researchtrace.db',
  db_size_bytes: 102400,
  object_count: 50,
  total_size: 512000,
  referenced_objects: 45,
  unreferenced_objects: 5,
  missing_objects: 0,
  orphan_database_records: 0,
  reclaimable_size: 25600,
  running_run_count: 0,
  objects_by_kind: { image: 10, log: 20, model: 15, other: 5 },
  objects_by_reference_type: { referenced: 45, unreferenced: 5, missing: 0 },
  warnings: [],
}

const mockGcPlan = {
  schema_version: 1,
  candidate_objects: [
    { object_id: 'abc123', checksum: 'abc123def456', path: 'ab/cdef456', size: 1024, reason: 'unreferenced' },
  ],
  protected_objects: [],
  missing_objects: [],
  reclaimable_size: 1024,
  running_run_count: 0,
  safe_to_execute: true,
  reasons: [],
}

const mockOrphanReport = {
  schema_version: 1,
  generated_at: '2024-01-15T10:00:00Z',
  unreferenced_objects: [],
  missing_objects: [],
  orphan_artifact_records: [],
  orphan_run_object_references: [],
  orphan_export_references: [],
  orphan_log_references: [],
  stale_temporary_objects: [],
  summary: { total_issues: 0 },
}

describe('Storage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetStorageStats.mockResolvedValue(mockStorageStats)
    mockRunGcDryRun.mockResolvedValue(mockGcPlan)
    mockGetOrphans.mockResolvedValue(mockOrphanReport)
  })

  it('shows loading state', () => {
    mockGetStorageStats.mockReturnValue(new Promise(() => {}))
    render(<Storage />)
    expect(screen.getByText(/loading/i)).toBeInTheDocument()
  })

  it('shows storage stats', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByText('50')).toBeInTheDocument()
    })
  })

  it('shows GC section', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByText(/garbage collection/i)).toBeInTheDocument()
    })
  })

  it('shows vacuum section', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByText(/database vacuum/i)).toBeInTheDocument()
    })
  })

  it('shows orphan report', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByText(/orphan report/i)).toBeInTheDocument()
    })
  })

  it('shows GC confirm dialog', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /run gc/i })).toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: /run gc/i }))
    expect(screen.getByText(/confirm delete/i)).toBeInTheDocument()
    expect(screen.getByText(/cancel/i)).toBeInTheDocument()
  })

  it('cancels GC', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /run gc/i })).toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: /run gc/i }))
    await userEvent.click(screen.getByText(/cancel/i))
    expect(screen.queryByText(/confirm delete/i)).not.toBeInTheDocument()
  })

  it('executes GC with confirmation', async () => {
    mockRunGc.mockResolvedValue({ removed_count: 1 })
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /run gc/i })).toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: /run gc/i }))
    await userEvent.click(screen.getByText(/confirm delete/i))

    await waitFor(() => {
      expect(mockRunGc).toHaveBeenCalled()
    })
  })

  it('shows vacuum confirm dialog', async () => {
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /vacuum/i })).toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: /vacuum/i }))
    expect(screen.getByText(/confirm vacuum/i)).toBeInTheDocument()
  })

  it('shows running run warning', async () => {
    mockGetStorageStats.mockResolvedValue({
      ...mockStorageStats,
      running_run_count: 2,
    })
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByText('2')).toBeInTheDocument()
    })
  })

  it('shows error on stats failure', async () => {
    mockGetStorageStats.mockRejectedValue(new Error('Stats failed'))
    render(<Storage />)
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
