import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Failures } from '../pages/Failures'

vi.mock('../api/client', () => ({
  api: {
    getFailures: vi.fn().mockResolvedValue({ data: [], pagination: {} }),
    createFailure: vi.fn(),
    deleteFailure: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetFailures = api.getFailures as ReturnType<typeof vi.fn>
const mockCreateFailure = api.createFailure as ReturnType<typeof vi.fn>

describe('Failures', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetFailures.mockResolvedValue({ data: [], pagination: {} })
  })

  it('shows empty state', async () => {
    render(<Failures />)
    await waitFor(() => {
      expect(screen.getByText(/no failures recorded/i)).toBeInTheDocument()
    })
  })

  it('shows create form', async () => {
    render(<Failures />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/root cause/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/record failure/i)).toBeInTheDocument()
  })

  it('creates failure', async () => {
    mockCreateFailure.mockResolvedValue({ id: '123' })
    render(<Failures />)

    await waitFor(() => {
      expect(screen.getByPlaceholderText(/root cause/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/root cause/i)
    await userEvent.type(input, 'Bad data quality')
    await userEvent.click(screen.getByText(/record failure/i))

    await waitFor(() => {
      expect(mockCreateFailure).toHaveBeenCalledWith({
        category: 'unknown',
        root_cause: 'Bad data quality',
      })
    })
  })

  it('shows failures list', async () => {
    mockGetFailures.mockResolvedValue({
      data: [
        { id: '1', category: 'data', root_cause: 'Missing values', created_at: '2024-01-15' },
        { id: '2', category: 'config', root_cause: 'Wrong learning rate', created_at: '2024-01-16' },
      ],
      pagination: {},
    })
    render(<Failures />)
    await waitFor(() => {
      expect(screen.getByText('Missing values')).toBeInTheDocument()
    })
    expect(screen.getByText('Wrong learning rate')).toBeInTheDocument()
  })

  it('shows error state', async () => {
    mockGetFailures.mockRejectedValue(new Error('Failed to load'))
    render(<Failures />)
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
