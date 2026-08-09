import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Groups } from '../pages/Groups'

vi.mock('../api/client', () => ({
  api: {
    getGroups: vi.fn().mockResolvedValue({ data: [], pagination: {} }),
    createGroup: vi.fn(),
    deleteGroup: vi.fn(),
    addRunToGroup: vi.fn(),
    removeRunFromGroup: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetGroups = api.getGroups as ReturnType<typeof vi.fn>
const mockCreateGroup = api.createGroup as ReturnType<typeof vi.fn>

describe('Groups', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockGetGroups.mockResolvedValue({ data: [], pagination: {} })
  })

  it('shows empty state', async () => {
    render(<Groups />)
    await waitFor(() => {
      expect(screen.getByText(/no experiment groups/i)).toBeInTheDocument()
    })
  })

  it('shows create form', async () => {
    render(<Groups />)
    await waitFor(() => {
      expect(screen.getByPlaceholderText(/group name/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /create/i })).toBeInTheDocument()
  })

  it('creates group', async () => {
    mockCreateGroup.mockResolvedValue({ id: '123', name: 'Test Group' })
    render(<Groups />)

    await waitFor(() => {
      expect(screen.getByPlaceholderText(/group name/i)).toBeInTheDocument()
    })

    const input = screen.getByPlaceholderText(/group name/i)
    await userEvent.type(input, 'Test Group')
    await userEvent.click(screen.getByRole('button', { name: /create/i }))

    await waitFor(() => {
      expect(mockCreateGroup).toHaveBeenCalledWith({ name: 'Test Group', group_type: 'custom' })
    })
  })

  it('shows groups list', async () => {
    mockGetGroups.mockResolvedValue({
      data: [
        { id: '1', name: 'Group A', group_type: 'baseline', member_count: 5 },
        { id: '2', name: 'Group B', group_type: 'ablation', member_count: 3 },
      ],
      pagination: {},
    })
    render(<Groups />)
    await waitFor(() => {
      expect(screen.getByText('Group A')).toBeInTheDocument()
    })
    expect(screen.getByText('Group B')).toBeInTheDocument()
  })

  it('shows error state', async () => {
    mockGetGroups.mockRejectedValue(new Error('Failed to load'))
    render(<Groups />)
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })
})
