import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import { MetricCard } from '../MetricCard'

describe('MetricCard', () => {
  it('renders metric name and value', () => {
    render(<MetricCard name="accuracy" value={0.95} />)
    expect(screen.getByText('accuracy')).toBeInTheDocument()
    expect(screen.getByText('0.95')).toBeInTheDocument()
  })

  it('renders unit when provided', () => {
    render(<MetricCard name="loss" value={0.231} unit="cross_entropy" />)
    expect(screen.getByText('cross_entropy')).toBeInTheDocument()
  })

  it('renders source type and confidence', () => {
    render(<MetricCard name="f1" value={0.88} sourceType="inferred_log" confidence={0.6} />)
    expect(screen.getByText(/inferred_log/)).toBeInTheDocument()
    expect(screen.getByText(/60%/)).toBeInTheDocument()
  })

  it('renders text value for string metrics', () => {
    render(<MetricCard name="status" value="converged" />)
    expect(screen.getByText('converged')).toBeInTheDocument()
  })
})
