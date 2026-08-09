import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Decisions } from '../pages/Decisions'

vi.mock('../api/client', () => ({
  api: {
    getDecisions: vi.fn().mockResolvedValue({ data: [], pagination: {} }),
    createDecision: vi.fn(),
    deleteDecision: vi.fn(),
    linkEvidence: vi.fn(),
    unlinkEvidence: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetDecisions = api.getDecisions as ReturnType<typeof vi.fn>
const mockCreateDecision = api.createDecision as ReturnType<typeof vi.fn>

describe('Decisions', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetDecisions.mockResolvedValue({ data: [], pagination: {} })
  })

  it('shows empty state', async () => {
    render(<Decisions />)
    await waitFor(() => {
      expect(screen.getByText(/no research decisions/i)).toBeInTheDocument()
    })
  })

  it('shows create form', async () => {
    render(<Decisions />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/question/i)).toBeInTheDocument()
    })
    expect(screen.getByPlaceholderText(/decision/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /record decision/i })).toBeInTheDocument()
  })

  it('creates decision', async () => {
    mockCreateDecision.mockResolvedValue({ id: '123' })
    render(<Decisions />)

    await waitFor(() => {
      expect(screen.getByPlaceholderText(/question/i)).toBeInTheDocument()
    })

    const questionInput = screen.getByPlaceholderText(/question/i)
    const decisionInput = screen.getByPlaceholderText(/decision/i)
    await userEvent.type(questionInput, 'Should we use model A?')
    await userEvent.type(decisionInput, 'Yes, model A is better')
    await userEvent.click(screen.getByRole('button', { name: /record decision/i }))

    await waitFor(() => {
      expect(mockCreateDecision).toHaveBeenCalledWith({
        question: 'Should we use model A?',
        decision: 'Yes, model A is better',
      })
    })
  })

  it('shows decisions list', async () => {
    mockGetDecisions.mockResolvedValue({
      data: [
        { id: '1', question: 'Q1?', decision: 'D1', status: 'open', created_at: '2024-01-15' },
        { id: '2', question: 'Q2?', decision: 'D2', status: 'closed', created_at: '2024-01-16' },
      ],
      pagination: {},
    })
    render(<Decisions />)
    await waitFor(() => {
      expect(screen.getByText('Q1?')).toBeInTheDocument()
    })
    expect(screen.getByText('Q2?')).toBeInTheDocument()
  })

  it('shows error state', async () => {
    mockGetDecisions.mockRejectedValue(new Error('Failed to load'))
    render(<Decisions />)
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
