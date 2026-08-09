import { fireEvent, render as testingLibraryRender, screen, waitFor } from '@testing-library/react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import App from '../App'
import { api } from '../api/client'
import { AppShell } from '../components/AppShell'
import { RunCard } from '../components/RunCard'
import { I18nProvider } from '../i18n'
import { mockRun } from './mocks'
import { render } from './render'

describe('React Router v7 declarative compatibility', () => {
  it('renders the root route and navigation menu', async () => {
    vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], total: 0, limit: 100, offset: 0 })

    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Experiment Timeline' })).toBeInTheDocument()
    expect(screen.getByRole('navigation')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Dashboard' })).toHaveClass('active')
  })

  it('marks a non-root NavLink active', () => {
    render(<AppShell><div>content</div></AppShell>, { initialEntries: ['/compare'] })

    expect(screen.getByRole('link', { name: 'Compare' })).toHaveClass('active')
    expect(screen.getByRole('link', { name: 'Dashboard' })).not.toHaveClass('active')
  })

  it('uses programmatic navigation for a run card', async () => {
    render(
      <Routes>
        <Route path="/" element={<RunCard run={mockRun} />} />
        <Route path="/runs/:runId" element={<div>run detail target</div>} />
      </Routes>,
    )

    fireEvent.click(screen.getByText('test-run'))

    expect(await screen.findByText('run detail target')).toBeInTheDocument()
  })

  it('redirects an unknown route to the dashboard', async () => {
    vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], total: 0, limit: 100, offset: 0 })

    render(<App />, { initialEntries: ['/does-not-exist'] })

    expect(await screen.findByRole('heading', { name: 'Experiment Timeline' })).toBeInTheDocument()
  })

  it('starts under BrowserRouter and handles a direct run URL', async () => {
    window.history.pushState({}, '', '/runs/direct-run')

    testingLibraryRender(
      <I18nProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/runs/:runId" element={<div>direct run route</div>} />
          </Routes>
        </BrowserRouter>
      </I18nProvider>,
    )

    await waitFor(() => expect(screen.getByText('direct run route')).toBeInTheDocument())
  })
})
