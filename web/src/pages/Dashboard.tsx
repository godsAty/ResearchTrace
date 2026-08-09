import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { RunCard } from '../components/RunCard'
import { FilterBar } from '../components/FilterBar'
import { EmptyState } from '../components/EmptyState'
import { useTranslation } from '../i18n'

export function Dashboard() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState<{ status?: string; tag?: string; search?: string }>({})

  const { data, isLoading, error } = useQuery({
    queryKey: ['runs', filters],
    queryFn: () => api.getRuns({
      limit: 100,
      status: filters.status || undefined,
      tag: filters.tag || undefined,
    }),
  })

  const filteredRuns = data?.runs.filter(run => {
    if (filters.search) {
      const q = filters.search.toLowerCase()
      return (run.display_command || '').toLowerCase().includes(q) ||
             (run.name || '').toLowerCase().includes(q) ||
             run.id.toLowerCase().includes(q)
    }
    return true
  }) || []

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('dashboard.title')}
      </h1>

      <FilterBar onFilterChange={setFilters} />

      {isLoading && (
        <div className="loading">
          <div className="spinner" />
          <span style={{ marginLeft: '0.75rem' }}>{t('common.loading')}</span>
        </div>
      )}

      {error && (
        <div className="card" style={{ borderColor: 'var(--status-failure)', padding: '1rem' }}>
          <p style={{ color: 'var(--status-failure)' }}>{t('common.error')}: {(error as Error).message}</p>
        </div>
      )}

      {!isLoading && !error && filteredRuns.length === 0 && (
        <EmptyState
          title={t('dashboard.empty')}
          message={t('dashboard.emptyHint')}
        />
      )}

      {!isLoading && !error && filteredRuns.length > 0 && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <span style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>
            {t('dashboard.totalRuns', { count: data?.total || 0 })}
          </span>
        </div>
      )}

      <div className="timeline">
        {filteredRuns.map(run => (
          <RunCard key={run.id} run={run} />
        ))}
      </div>
    </div>
  )
}
