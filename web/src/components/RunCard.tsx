import { useNavigate } from 'react-router-dom'
import { StatusBadge } from './StatusBadge'
import { formatDateTime, useTranslation } from '../i18n'
import type { RunSummary } from '../api/client'

interface RunCardProps {
  run: RunSummary
}

function formatDuration(ms: number | null): string {
  if (ms == null) return '-'
  if (ms < 1000) return `${ms}ms`
  const s = ms / 1000
  if (s < 60) return `${s.toFixed(1)}s`
  return `${(s / 60).toFixed(1)}m`
}

export function RunCard({ run }: RunCardProps) {
  const { t, locale } = useTranslation()
  const navigate = useNavigate()
  const startDate = run.started_at ? formatDateTime(run.started_at, locale) : '-'

  return (
    <div className="run-card" onClick={() => navigate(`/runs/${run.id}`)}>
      <span className="run-id">{run.id.slice(0, 8)}</span>
      <div className="run-info">
        <div className="run-command">{run.display_command || t('run.noCommand')}</div>
        <div className="run-meta">
          {startDate}
          {run.tags.length > 0 && ` · ${run.tags.join(', ')}`}
        </div>
      </div>
      <StatusBadge status={run.status} />
      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', color: 'var(--text-muted)', minWidth: 60, textAlign: 'right' }}>
        {formatDuration(run.duration_ms)}
      </span>
    </div>
  )
}
