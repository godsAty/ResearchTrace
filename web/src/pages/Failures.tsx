import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { formatDate, useTranslation } from '../i18n'

export function Failures() {
  const { t, locale } = useTranslation()
  const queryClient = useQueryClient()
  const [category, setCategory] = useState('unknown')
  const [rootCause, setRootCause] = useState('')

  const { data: failuresResponse, isLoading, error } = useQuery({
    queryKey: ['failures'],
    queryFn: () => api.getFailures(),
  })

  const failures = failuresResponse?.data || failuresResponse || []

  const createMutation = useMutation({
    mutationFn: () => api.createFailure({ category, root_cause: rootCause }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['failures'] })
      setRootCause('')
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => {
      if (!window.confirm(t('failures.confirmDelete'))) {
        return Promise.reject(new Error(t('common.cancelled')))
      }
      return api.deleteFailure(id)
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['failures'] }),
  })

  if (isLoading) return <div className="loading"><div className="spinner" /></div>
  if (error) return <div className="error-boundary"><h3>{t('failures.error')}</h3><p>{(error as Error).message}</p></div>

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>{t('failures.title')}</h1>

      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.5rem' }}>
        <select className="filter-input" value={category} onChange={e => setCategory(e.target.value)} style={{ minWidth: 150 }}>
          <option value="convergence">{t('failures.categories.convergence')}</option>
          <option value="data">{t('failures.categories.data')}</option>
          <option value="config">{t('failures.categories.config')}</option>
          <option value="resource">{t('failures.categories.resource')}</option>
          <option value="code">{t('failures.categories.code')}</option>
          <option value="unknown">{t('failures.categories.unknown')}</option>
        </select>
        <input className="filter-input" placeholder={t('failures.rootCausePlaceholder')} value={rootCause} onChange={e => setRootCause(e.target.value)} style={{ flex: 1 }} />
        <button className="btn btn-primary" onClick={() => createMutation.mutate()}>{t('failures.record')}</button>
      </div>

      {!(failures as any)?.data?.length && !(Array.isArray(failures) && failures.length) ? (
        <EmptyState title={t('failures.noFailures')} message={t('failures.noFailuresHint')} />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {((failures as any)?.data || failures || []).map((f: any) => (
            <div key={f.id} className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <div>
                <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--accent)', textTransform: 'uppercase' }}>{f.category}</span>
                <div style={{ color: 'var(--text-secondary)', marginTop: '0.25rem' }}>{f.root_cause || '-'}</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                  {formatDate(f.created_at, locale)}
                </div>
              </div>
              <button className="btn" onClick={() => deleteMutation.mutate(f.id)} style={{ fontSize: '0.75rem' }}>{t('failures.delete')}</button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
