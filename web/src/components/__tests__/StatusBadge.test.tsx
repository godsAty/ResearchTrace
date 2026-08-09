import { render, screen } from '../../test/render'
import { describe, it, expect } from 'vitest'
import { StatusBadge } from '../StatusBadge'

describe('StatusBadge', () => {
  it('renders succeeded status', () => {
    render(<StatusBadge status="succeeded" />)
    const badge = screen.getByText('Succeeded')
    expect(badge).toBeInTheDocument()
    expect(badge).toHaveClass('status-succeeded')
  })

  it('renders failed status', () => {
    render(<StatusBadge status="failed" />)
    const badge = screen.getByText('Failed')
    expect(badge).toBeInTheDocument()
    expect(badge).toHaveClass('status-failed')
  })

  it('renders running status', () => {
    render(<StatusBadge status="running" />)
    expect(screen.getByText('Running')).toHaveClass('status-running')
  })
})
