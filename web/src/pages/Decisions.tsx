import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { formatDate, formatStatus, useTranslation } from '../i18n'

export function Decisions() {
  const { t, locale } = useTranslation()
  const queryClient = useQueryClient()
  const [question, setQuestion] = useState('')
  const [decision, setDecision] = useState('')

  const { data: decisionsResponse, isLoading, error } = useQuery({
    queryKey: ['decisions'],
    queryFn: () => api.getDecisions(),
  })

  const decisions = decisionsResponse?.data || decisionsResponse || []

  const createMutation = useMutation({
    mutationFn: () => api.createDecision({ question, decision }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['decisions'] })
      setQuestion('')
      setDecision('')
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => {
      if (!window.confirm(t('decisions.confirmDelete'))) {
        return Promise.reject(new Error(t('common.cancelled')))
      }
      return api.deleteDecision(id)
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['decisions'] }),
  })

  if (isLoading) return <div className="loading"><div className="spinner" /></div>
  if (error) return <div className="error-boundary"><h3>{t('decisions.error')}</h3><p>{(error as Error).message}</p></div>

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>{t('decisions.title')}</h1>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', marginBottom: '1.5rem' }}>
        <input className="filter-input" placeholder={t('decisions.questionPlaceholder')} value={question} onChange={e => setQuestion(e.target.value)} />
        <input className="filter-input" placeholder={t('decisions.decisionPlaceholder')} value={decision} onChange={e => setDecision(e.target.value)} />
        <button className="btn btn-primary" onClick={() => createMutation.mutate()} disabled={!question.trim() || !decision.trim()}>{t('decisions.record')}</button>
      </div>

      {!(decisions as any)?.data?.length && !(Array.isArray(decisions) && decisions.length) ? (
        <EmptyState title={t('decisions.noDecisions')} message={t('decisions.noDecisionsHint')} />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {((decisions as any)?.data || decisions || []).map((d: any) => (
            <div key={d.id} className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <div>
                  <div style={{ fontWeight: 600 }}>{d.question}</div>
                  <div style={{ color: 'var(--text-secondary)', marginTop: '0.25rem' }}>{d.decision}</div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
                    {formatStatus(d.status, t)} · {formatDate(d.created_at, locale)}
                  </div>
                </div>
                <button className="btn" onClick={() => deleteMutation.mutate(d.id)} style={{ fontSize: '0.75rem' }}>{t('decisions.delete')}</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
