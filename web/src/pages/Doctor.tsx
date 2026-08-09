import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { formatDateTime, useTranslation } from '../i18n'

interface DoctorCheck {
  code: string
  status: string
  message: string
  details?: string
  repairable?: boolean
}

interface DoctorResponse {
  schema_version: number
  generated_at: string
  overall_status: string
  checks: DoctorCheck[]
  warnings: string[]
}

export function Doctor() {
  const { t, locale } = useTranslation()
  const { data: doctor, isLoading, error, refetch } = useQuery<DoctorResponse>({
    queryKey: ['doctor'],
    queryFn: () => api.getDoctor(),
  })

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'healthy':
      case 'ok': return 'var(--status-success)'
      case 'degraded':
      case 'warning': return 'var(--status-warning)'
      case 'unhealthy':
      case 'error': return 'var(--status-failure)'
      default: return 'var(--text-muted)'
    }
  }

  const getStatusLabel = (status: string) => {
    switch (status) {
      case 'healthy': return t('doctor.healthy')
      case 'degraded': return t('doctor.degraded')
      case 'unhealthy': return t('doctor.unhealthy')
      case 'ok': return t('doctor.ok')
      case 'warning': return t('doctor.warning')
      case 'error': return t('doctor.errorStatus')
      default: return status
    }
  }

  if (isLoading) {
    return (
      <div>
        <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>{t('doctor.title')}</h1>
        <div className="loading"><div className="spinner" /><span style={{ marginLeft: '0.75rem' }}>{t('doctor.running')}</span></div>
      </div>
    )
  }

  if (error) {
    return (
      <div>
        <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>{t('doctor.title')}</h1>
        <div className="card" style={{ borderColor: 'var(--status-failure)' }}>
          <div style={{ color: 'var(--status-failure)', marginBottom: '0.5rem' }}>
            {t('doctor.error')}
          </div>
          <div style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            {(error as Error)?.message || t('common.error')}
          </div>
          <button className="btn" onClick={() => refetch()} style={{ marginTop: '0.5rem' }}>
            {t('doctor.retry')}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('doctor.title')}
      </h1>

      {/* Overall Status */}
      {doctor && (
        <div className="card" style={{ marginBottom: '1rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.5rem' }}>
            <span style={{
              fontSize: '1.5rem',
              fontWeight: 700,
              color: getStatusColor(doctor.overall_status),
            }}>
              {getStatusLabel(doctor.overall_status)}
            </span>
            <button className="btn" onClick={() => refetch()} style={{ fontSize: '0.75rem' }}>
              {t('doctor.refresh')}
            </button>
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
            {t('doctor.lastChecked')} {formatDateTime(doctor.generated_at, locale)}
          </div>
        </div>
      )}

      {/* Warnings */}
      {doctor?.warnings && doctor.warnings.length > 0 && (
        <div className="card" style={{ borderColor: 'var(--status-warning)', marginBottom: '1rem' }}>
          <div style={{ fontWeight: 600, color: 'var(--status-warning)', marginBottom: '0.5rem' }}>
            {t('doctor.warnings')}
          </div>
          {doctor.warnings.map((w, i) => (
            <div key={i} style={{ fontSize: '0.875rem' }}>{w}</div>
          ))}
        </div>
      )}

      {/* Checks */}
      {doctor?.checks && doctor.checks.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {doctor.checks.map((check) => (
            <div key={check.code} className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div style={{ fontWeight: 600 }}>{check.code.replace(/_/g, ' ')}</div>
                <span style={{
                  fontSize: '0.75rem',
                  padding: '0.125rem 0.5rem',
                  borderRadius: '4px',
                  background: check.status === 'ok' ? 'var(--status-success-bg)' :
                    check.status === 'warning' ? 'var(--status-warning-bg)' : 'var(--status-failure-bg)',
                  color: getStatusColor(check.status),
                }}>
                  {getStatusLabel(check.status)}
                </span>
              </div>
              <div style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
                {check.message}
              </div>
              {check.repairable && (
                <div style={{ marginTop: '0.5rem' }}>
                  <button className="btn" style={{ fontSize: '0.75rem' }}>
                    {t('doctor.repair')}
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Empty state */}
      {!doctor?.checks?.length && (
        <div className="empty-state">
          <h3>{t('doctor.noData')}</h3>
          <p>{t('doctor.noDataHint')}</p>
        </div>
      )}
    </div>
  )
}
