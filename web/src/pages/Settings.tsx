import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { useTranslation } from '../i18n'

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(0)} MB`
}

export function Settings() {
  const { t } = useTranslation()
  const { data: settings, isLoading } = useQuery({
    queryKey: ['settings'],
    queryFn: () => api.getSettings(),
  })

  if (isLoading) return <div className="loading"><div className="spinner" /></div>
  if (!settings) return null

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('settings.title')}
      </h1>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
        <div className="card">
          <div className="card-header">{t('settings.project')}</div>
          <div style={{ fontSize: '0.875rem' }}>
            <div style={{ marginBottom: '0.5rem' }}>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.projectName')}:</span> {settings.project_name}
            </div>
            <div>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.projectRoot')}:</span>{' '}
              <code style={{ fontSize: '0.8rem' }}>{settings.project_root}</code>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">{t('settings.capture')}</div>
          <div style={{ fontSize: '0.875rem' }}>
            <div style={{ marginBottom: '0.5rem' }}>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.artifactMax')}:</span> {formatBytes(settings.artifact_max_bytes)}
            </div>
            <div style={{ marginBottom: '0.5rem' }}>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.redact')}:</span>{' '}
              {settings.redact_logs ? t('common.enabled') : t('common.disabled')}
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">{t('settings.web')}</div>
          <div style={{ fontSize: '0.875rem' }}>
            <div style={{ marginBottom: '0.5rem' }}>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.host')}:</span> {settings.host}
            </div>
            <div style={{ marginBottom: '0.5rem' }}>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.port')}:</span> {settings.port || t('settings.auto')}
            </div>
            <div>
              <span style={{ color: 'var(--text-muted)' }}>{t('settings.language')}:</span> {settings.language}
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">{t('settings.ignorePatterns')}</div>
          <div style={{ fontSize: '0.8rem', fontFamily: 'var(--font-mono)' }}>
            {settings.ignore_patterns.map((p, i) => (
              <div key={i} style={{ marginBottom: '0.25rem' }}>{p}</div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
