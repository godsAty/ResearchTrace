import type { RunDetail } from '../api/client'
import { StatusBadge } from './StatusBadge'
import { useTranslation } from '../i18n'

interface CompareTableProps {
  runs: RunDetail[]
}

export function CompareTable({ runs }: CompareTableProps) {
  const { t } = useTranslation()

  if (runs.length < 2) return null

  const allMetricNames = new Set<string>()
  runs.forEach(r => r.metrics.forEach(m => {
    if (m.numeric_value != null) allMetricNames.add(m.name)
  }))

  return (
    <table>
      <thead>
        <tr>
          <th>{t('compareTable.field')}</th>
          {runs.map(r => (
            <th key={r.id}>{r.id.slice(0, 8)}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>{t('compareTable.status')}</td>
          {runs.map(r => <td key={r.id}><StatusBadge status={r.status} /></td>)}
        </tr>
        <tr>
          <td>{t('compareTable.command')}</td>
          {runs.map(r => <td key={r.id} style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem' }}>{r.display_command || '-'}</td>)}
        </tr>
        <tr>
          <td>{t('compareTable.exitCode')}</td>
          {runs.map(r => <td key={r.id}>{r.exit_code ?? '-'}</td>)}
        </tr>
        <tr>
          <td>{t('compareTable.duration')}</td>
          {runs.map(r => <td key={r.id}>{r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : '-'}</td>)}
        </tr>
        <tr>
          <td>{t('compareTable.gitBranch')}</td>
          {runs.map(r => <td key={r.id}>{r.git?.branch || '-'}</td>)}
        </tr>
        <tr>
          <td>{t('compareTable.gitCommit')}</td>
          {runs.map(r => <td key={r.id} style={{ fontFamily: 'var(--font-mono)' }}>{r.git?.commit_sha?.slice(0, 8) || '-'}</td>)}
        </tr>
        <tr>
          <td>{t('compareTable.dirty')}</td>
          {runs.map(r => <td key={r.id}>{r.git?.repository_dirty ? t('common.yes') : t('common.no')}</td>)}
        </tr>
        {Array.from(allMetricNames).sort().map(name => (
          <tr key={name}>
            <td style={{ fontWeight: 500 }}>{name}</td>
            {runs.map(r => {
              const m = r.metrics.find(m => m.name === name && m.numeric_value != null)
              return <td key={r.id} style={{ fontFamily: 'var(--font-mono)' }}>{m?.numeric_value?.toFixed(6) || '-'}</td>
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
