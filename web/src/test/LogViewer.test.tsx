import { render, screen } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi } from 'vitest'
import { LogViewer } from '../components/LogViewer'

describe('LogViewer', () => {
  const mockLines = ['line 1', 'line 2', 'line 3', 'line 4', 'line 5']

  it('renders lines', () => {
    render(<LogViewer lines={mockLines} />)
    expect(screen.getByText(/line 1/)).toBeInTheDocument()
  })

  it('shows empty state', () => {
    render(<LogViewer lines={[]} />)
    expect(screen.getByText('(empty)')).toBeInTheDocument()
  })

  it('shows line count', () => {
    render(<LogViewer lines={mockLines} />)
    expect(screen.getByText(/5 line/)).toBeInTheDocument()
  })

  it('shows writing indicator', () => {
    render(<LogViewer lines={mockLines} writing={true} />)
    expect(screen.getByText(/writing/i)).toBeInTheDocument()
  })

  it('shows finalized indicator', () => {
    render(<LogViewer lines={mockLines} finalized={true} />)
    expect(screen.getByText(/finalized/i)).toBeInTheDocument()
  })

  it('shows load more button', async () => {
    const onLoadMore = vi.fn()
    render(<LogViewer lines={mockLines} hasMore={true} onLoadMore={onLoadMore} />)
    const button = screen.getByText(/load more/i)
    expect(button).toBeInTheDocument()
    await userEvent.click(button)
    expect(onLoadMore).toHaveBeenCalled()
  })

  it('shows tail button', () => {
    const onTail = vi.fn()
    render(<LogViewer lines={mockLines} onTail={onTail} />)
    const button = screen.getByText(/tail/i)
    expect(button).toBeInTheDocument()
  })

  it('shows warnings', () => {
    render(<LogViewer lines={mockLines} warnings={['Warning 1', 'Warning 2']} />)
    expect(screen.getByText(/Warning 1/)).toBeInTheDocument()
    expect(screen.getByText(/Warning 2/)).toBeInTheDocument()
  })

  it('filters by search', async () => {
    render(<LogViewer lines={mockLines} />)
    const input = screen.getByPlaceholderText(/search/i)
    await userEvent.type(input, 'line 1')
    expect(screen.getByText(/line 1/)).toBeInTheDocument()
  })
})
