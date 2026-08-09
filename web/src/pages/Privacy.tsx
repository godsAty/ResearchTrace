import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { formatPrivacyValue, useTranslation } from '../i18n'

export function Privacy() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [scanRunId, setScanRunId] = useState('')
  const [artifactId, setArtifactId] = useState('')
  const [forceRescan, setForceRescan] = useState(false)

  const { data: summary, isLoading, error } = useQuery({
    queryKey: ['privacy-summary'],
    queryFn: () => api.getPrivacySummary(),
  })

  const scanMutation = useMutation({
    mutationFn: (runId: string) => api.scanPrivacy(runId, forceRescan),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['privacy-summary'] })
      setScanRunId('')
    },
  })

  const explainMutation = useMutation({
    mutationFn: (id: string) => api.getArtifactPrivacy(id),
  })

  if (isLoading) return <div className="loading"><div className="spinner" /><span style={{ marginLeft: '0.75rem' }}>{t('common.loading')}</span></div>
  if (error) return <div className="card" style={{ color: 'var(--status-failure)' }}>{t('privacy.error')}</div>

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('privacy.title')}
      </h1>

      {/* Summary Card */}
      {summary && (
        <div className="card" style={{ marginBottom: '1rem' }}>
          <div className="card-header">{t('privacy.summary')}</div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '1rem' }}>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{summary.total_artifacts}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('privacy.totalArtifacts')}</div>
            </div>
            {Object.entries(summary.by_decision || {}).map(([decision, count]) => (
              <div key={decision}>
                <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{count}</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{formatPrivacyValue(decision, t)}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Scan by Run */}
      <div className="card" style={{ marginBottom: '1rem' }}>
        <div className="card-header">{t('privacy.scanByRun')}</div>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <input
            className="filter-input"
            placeholder={t('privacy.runIdPlaceholder')}
            value={scanRunId}
            onChange={e => setScanRunId(e.target.value)}
          />
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', fontSize: '0.875rem' }}>
            <input
              type="checkbox"
              checked={forceRescan}
              onChange={e => setForceRescan(e.target.checked)}
            />
            {t('privacy.forceRescan')}
          </label>
          <button
            className="btn btn-primary"
            onClick={() => scanMutation.mutate(scanRunId)}
            disabled={!scanRunId.trim() || scanMutation.isPending}
          >
            {scanMutation.isPending ? t('privacy.scanning') : t('privacy.scan')}
          </button>
        </div>
        {scanMutation.isError && (
          <div style={{ color: 'var(--status-failure)', marginTop: '0.5rem', fontSize: '0.875rem' }}>
            {t('common.error')}: {(scanMutation.error as Error)?.message}
          </div>
        )}
        {scanMutation.data && (
          <div style={{ marginTop: '0.5rem', fontSize: '0.875rem' }}>
            {t('privacy.scanComplete', { count: scanMutation.data.results?.length || 0 })}
          </div>
        )}
      </div>

      {/* Artifact Explain */}
      <div className="card" style={{ marginBottom: '1rem' }}>
        <div className="card-header">{t('privacy.explain')}</div>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <input
            className="filter-input"
            placeholder={t('privacy.artifactIdPlaceholder')}
            value={artifactId}
            onChange={e => setArtifactId(e.target.value)}
          />
          <button
            className="btn btn-primary"
            onClick={() => explainMutation.mutate(artifactId)}
            disabled={!artifactId.trim() || explainMutation.isPending}
          >
            {explainMutation.isPending ? t('common.loading') : t('privacy.explainButton')}
          </button>
        </div>
        {explainMutation.isError && (
          <div style={{ color: 'var(--status-failure)', marginTop: '0.5rem', fontSize: '0.875rem' }}>
            {t('common.error')}: {(explainMutation.error as Error)?.message}
          </div>
        )}
        {explainMutation.data && (
          <div style={{ marginTop: '0.75rem', fontSize: '0.875rem' }}>
            <div><strong>{t('privacy.path')}:</strong> {explainMutation.data.original_relative_path}</div>
            <div><strong>{t('privacy.classification')}:</strong> {explainMutation.data.classification ? formatPrivacyValue(explainMutation.data.classification, t) : t('common.na')}</div>
            <div><strong>{t('privacy.contentRisk')}:</strong> {explainMutation.data.content_risk ? formatPrivacyValue(explainMutation.data.content_risk, t) : t('common.na')}</div>
            <div><strong>{t('privacy.scanStatus')}:</strong> {explainMutation.data.scan_status ? formatPrivacyValue(explainMutation.data.scan_status, t) : t('common.na')}</div>
            <div><strong>{t('privacy.decision')}:</strong> {explainMutation.data.policy_decision ? formatPrivacyValue(explainMutation.data.policy_decision, t) : t('common.na')}</div>
            <div><strong>{t('privacy.reason')}:</strong> {explainMutation.data.decision_reason ? `${t('privacy.backendReason')}: ${explainMutation.data.decision_reason}` : t('common.na')}</div>
          </div>
        )}
      </div>

      {/* Recent Runs for scanning */}
      <div className="card">
        <div className="card-header">{t('privacy.recentRuns')}</div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>
          {t('privacy.selectRunHint')}
        </p>
      </div>
    </div>
  )
}
