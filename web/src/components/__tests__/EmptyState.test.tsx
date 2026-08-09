import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import { EmptyState } from '../EmptyState'

describe('EmptyState', () => {
  it('renders title and message', () => {
    render(<EmptyState title="No data" message="Try running an experiment" />)
    expect(screen.getByText('No data')).toBeInTheDocument()
    expect(screen.getByText('Try running an experiment')).toBeInTheDocument()
  })
})
