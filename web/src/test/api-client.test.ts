import { describe, it, expect, vi, beforeEach } from 'vitest'
import { api } from '../api/client'

// Mock fetch globally
const mockFetch = vi.fn()
vi.stubGlobal('fetch', mockFetch)

describe('API Client', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('calls getHealth', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ status: 'ok', version: '0.1.0' }),
    })

    const result = await api.getHealth()
    expect(result).toEqual({ status: 'ok', version: '0.1.0' })
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/health', expect.objectContaining({
      headers: expect.objectContaining({
        'Content-Type': 'application/json',
      }),
    }))
  })

  it('calls getRuns with params', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ runs: [], total: 0, limit: 10, offset: 0 }),
    })

    await api.getRuns({ limit: 10, offset: 0, status: 'succeeded' })
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('limit=10'),
      expect.any(Object)
    )
  })

  it('calls compareRuns', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ runs: [], comparison: {} }),
    })

    await api.compareRuns(['run1', 'run2'])
    expect(mockFetch).toHaveBeenCalledWith(
      expect.stringContaining('ids=run1,run2'),
      expect.any(Object)
    )
  })

  it('calls scanPrivacy with force', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ results: [] }),
    })

    await api.scanPrivacy('run-123', true)
    expect(mockFetch).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        method: 'POST',
        body: expect.stringContaining('"force":true'),
      })
    )
  })

  it('calls runGc with confirm', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: () => Promise.resolve({ removed_count: 5 }),
    })

    await api.runGc()
    expect(mockFetch).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        method: 'POST',
        body: expect.stringContaining('"confirm":true'),
      })
    )
  })

  it('handles API errors', async () => {
    mockFetch.mockResolvedValue({
      ok: false,
      status: 404,
      text: () => Promise.resolve('Not found'),
    })

    await expect(api.getRun('nonexistent')).rejects.toThrow('API error 404')
  })

  it('handles 409 conflict', async () => {
    mockFetch.mockResolvedValue({
      ok: false,
      status: 409,
      text: () => Promise.resolve('Conflict'),
    })

    await expect(api.compareRuns(['run1', 'run2'])).rejects.toThrow('API error 409')
  })

  it('handles 500 server error', async () => {
    mockFetch.mockResolvedValue({
      ok: false,
      status: 500,
      text: () => Promise.resolve('Internal server error'),
    })

    await expect(api.getStorageStats()).rejects.toThrow('API error 500')
  })
})
