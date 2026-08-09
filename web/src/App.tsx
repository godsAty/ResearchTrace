import { Navigate, Routes, Route } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { Dashboard } from './pages/Dashboard'
import { RunDetail } from './pages/RunDetail'
import { Compare } from './pages/Compare'
import { Reports } from './pages/Reports'
import { Settings } from './pages/Settings'
import { Doctor } from './pages/Doctor'
import { Privacy } from './pages/Privacy'
import { Storage } from './pages/Storage'
import { Groups } from './pages/Groups'
import { Decisions } from './pages/Decisions'
import { Failures } from './pages/Failures'
import { ErrorBoundary } from './components/ErrorBoundary'

export default function App() {
  return (
    <ErrorBoundary>
      <AppShell>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/runs/:runId" element={<RunDetail />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/doctor" element={<Doctor />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/storage" element={<Storage />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/groups" element={<Groups />} />
          <Route path="/decisions" element={<Decisions />} />
          <Route path="/failures" element={<Failures />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </ErrorBoundary>
  )
}
