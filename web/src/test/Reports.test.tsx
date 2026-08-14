import { render, screen, waitFor } from './render'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { Reports } from '../pages/Reports'

vi.mock('../api/client', () => ({
  api: {
    getWeeklyReport: vi.fn(),
  },
}))

import { api } from '../api/client'

const mockGetWeeklyReport = api.getWeeklyReport as ReturnType<typeof vi.fn>

describe('Reports', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      value: vi.fn(() => 'blob:report-preview'),
    })
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      value: vi.fn(),
    })
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly',
      format: 'markdown',
      start_date: '2024-01-01T00:00:00Z',
      end_date: '2024-01-07T00:00:00Z',
      content: '# Weekly Report\n\nAll good.',
    })
  })

  it('shows empty state initially', () => {
    render(<Reports />)
    expect(screen.getByText(/generate a report/i)).toBeInTheDocument()
  })

  it('shows format selector', () => {
    render(<Reports />)
    expect(screen.getByRole('combobox')).toBeInTheDocument()
  })

  it('shows default markdown format', () => {
    render(<Reports />)
    const select = screen.getByRole('combobox') as HTMLSelectElement
    expect(select.value).toBe('markdown')
  })

  it('associates unique localized labels with both date inputs', () => {
    render(<Reports />, { locale: 'zh-CN' })
    const from = screen.getByLabelText('起始日期')
    const to = screen.getByLabelText('结束日期')
    expect(from).toHaveAttribute('type', 'date')
    expect(to).toHaveAttribute('type', 'date')
    expect(from.id).toBeTruthy()
    expect(to.id).toBeTruthy()
    expect(from.id).not.toBe(to.id)
  })

  it('generates report with markdown format', async () => {
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(mockGetWeeklyReport).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'markdown' })
      )
    })
  })

  it('switches to JSON format', async () => {
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly',
      format: 'json',
      start_date: '2024-01-01T00:00:00Z',
      end_date: '2024-01-07T00:00:00Z',
      content: '{"report_type":"weekly","summary":{"total_runs":1}}',
    })
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'json')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(mockGetWeeklyReport).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'json' })
      )
    })
  })

  it('switches to HTML format', async () => {
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly',
      format: 'html',
      start_date: '2024-01-01T00:00:00Z',
      end_date: '2024-01-07T00:00:00Z',
      content: '<!DOCTYPE html><html><body><h1>Report</h1></body></html>',
    })
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'html')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(mockGetWeeklyReport).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'html' })
      )
    })
  })

  it('shows loading state', async () => {
    mockGetWeeklyReport.mockReturnValue(new Promise(() => {}))
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(screen.getByText(/generating/i)).toBeInTheDocument()
    })
  })

  it('shows error state with retry', async () => {
    mockGetWeeklyReport.mockRejectedValue(new Error('Server error'))
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(screen.getByText(/error generating/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument()
  })

  it('shows copy and download buttons after generation', async () => {
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /copy/i })).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /download/i })).toBeInTheDocument()
  })

  it('shows report content', async () => {
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(screen.getByText(/^# Weekly Report/)).toBeInTheDocument()
    })
  })

  it('validates format request includes format param', async () => {
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'json')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(mockGetWeeklyReport).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'json' })
      )
    })
  })

  it('handles 422 error', async () => {
    mockGetWeeklyReport.mockRejectedValue(new Error('422: Invalid format'))
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(screen.getByText(/error/i)).toBeInTheDocument()
    })
  })

  it('handles 500 error', async () => {
    mockGetWeeklyReport.mockRejectedValue(new Error('500: Internal error'))
    render(<Reports />)
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => {
      expect(screen.getByText(/error generating/i)).toBeInTheDocument()
    })
  })

  it('creates_blob_url_when_supported', async () => {
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly',
      format: 'html',
      start_date: '2024-01-01T00:00:00Z',
      end_date: '2024-01-07T00:00:00Z',
      content: '<!DOCTYPE html><html><body><h1>Report</h1></body></html>',
    })
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'html')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => expect(screen.getByTitle(/html preview/i)).toHaveAttribute('src', 'blob:report-preview'))
    expect(URL.createObjectURL).toHaveBeenCalledOnce()
  })

  it('revokes_blob_url_on_unmount', async () => {
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly',
      format: 'html',
      start_date: '2024-01-01T00:00:00Z',
      end_date: '2024-01-07T00:00:00Z',
      content: '<p>first</p>',
    })
    const view = render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'html')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => expect(URL.createObjectURL).toHaveBeenCalledOnce())
    view.unmount()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:report-preview')
  })

  it('revokes_old_url_when_report_changes', async () => {
    const createObjectURL = URL.createObjectURL as ReturnType<typeof vi.fn>
    createObjectURL.mockReturnValueOnce('blob:first').mockReturnValueOnce('blob:second')
    mockGetWeeklyReport
      .mockResolvedValueOnce({
        report_type: 'weekly', format: 'html', start_date: '', end_date: '', content: '<p>first</p>',
      })
      .mockResolvedValueOnce({
        report_type: 'weekly', format: 'html', start_date: '', end_date: '', content: '<p>second</p>',
      })
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'html')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1))
    const fromInput = document.querySelector('input[type="date"]') as HTMLInputElement
    await userEvent.type(fromInput, '2024-02-01')
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(2))
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:first')
  })

  it('revokes_url_when_leaving_html_format', async () => {
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly', format: 'html', start_date: '', end_date: '', content: '<p>preview</p>',
    })
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'html')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => expect(URL.createObjectURL).toHaveBeenCalledOnce())
    await userEvent.selectOptions(screen.getByRole('combobox'), 'markdown')
    await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:report-preview'))
  })

  it('works_without_createObjectURL', async () => {
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: undefined })
    mockGetWeeklyReport.mockResolvedValue({
      report_type: 'weekly', format: 'html', start_date: '', end_date: '', content: '<p>preview</p>',
    })
    render(<Reports />)
    await userEvent.selectOptions(screen.getByRole('combobox'), 'html')
    await userEvent.click(screen.getByRole('button', { name: /generate/i }))
    await waitFor(() => expect(mockGetWeeklyReport).toHaveBeenCalled())
    expect(screen.queryByTitle(/html preview/i)).not.toBeInTheDocument()
  })
})
