import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { useTranslation } from '../i18n'

export function Storage() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [showGcConfirm, setShowGcConfirm] = useState(false)
  const [showVacuumConfirm, setShowVacuumConfirm] = useState(false)

  const { data: stats, isLoading, error } = useQuery({
    queryKey: ['storage-stats'],
    queryFn: () => api.getStorageStats(),
  })

  const { data: gcPlan } = useQuery({
    queryKey: ['gc-plan'],
    queryFn: () => api.runGcDryRun(),
  })

  const { data: orphans } = useQuery({
    queryKey: ['orphans'],
    queryFn: () => api.getOrphans(),
  })

  const gcMutation = useMutation({
    mutationFn: () => api.runGc(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['storage-stats'] })
      queryClient.invalidateQueries({ queryKey: ['gc-plan'] })
      queryClient.invalidateQueries({ queryKey: ['orphans'] })
      setShowGcConfirm(false)
    },
  })

  const vacuumMutation = useMutation({
    mutationFn: () => api.runVacuum(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['storage-stats'] })
      setShowVacuumConfirm(false)
    },
  })

  if (isLoading) return <div className="loading"><div className="spinner" /><span style={{ marginLeft: '0.75rem' }}>{t('storage.loading')}</span></div>
  if (error) return <div className="card" style={{ color: 'var(--status-failure)' }}>{t('storage.error')}</div>

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('storage.title')}
      </h1>

      {/* Stats Card */}
      {stats && (
        <div className="card" style={{ marginBottom: '1rem' }}>
          <div className="card-header">{t('storage.statistics')}</div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '1rem' }}>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{stats.object_count}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.objects')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{(stats.total_size / 1024).toFixed(1)} KB</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.totalSize')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{stats.referenced_objects}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.referenced')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{stats.unreferenced_objects}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.unreferenced')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{stats.missing_objects}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.missing')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{stats.orphan_database_records}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.orphanRecords')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{(stats.reclaimable_size / 1024).toFixed(1)} KB</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.reclaimable')}</div>
            </div>
            <div>
              <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{stats.running_run_count}</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{t('storage.runningRuns')}</div>
            </div>
          </div>
          {stats.warnings && stats.warnings.length > 0 && (
            <div style={{ marginTop: '0.75rem', fontSize: '0.875rem', color: 'var(--status-warning)' }}>
              {stats.warnings.map((w, i) => <div key={i}>{t('storage.gcWarning')} {w}</div>)}
            </div>
          )}
        </div>
      )}

      {/* GC Section */}
      <div className="card" style={{ marginBottom: '1rem' }}>
        <div className="card-header">{t('storage.gc')}</div>
        {gcPlan && (
          <div style={{ marginBottom: '0.75rem', fontSize: '0.875rem' }}>
            <div>{t('storage.gcCandidates')} {gcPlan.candidate_objects?.length || 0}</div>
            <div>{t('storage.gcReclaimable')} {((gcPlan.reclaimable_size || 0) / 1024).toFixed(1)} KB</div>
            {gcPlan.running_run_count > 0 && (
              <div style={{ color: 'var(--status-warning)' }}>
                {t('storage.gcRunningDetected', { count: gcPlan.running_run_count })}
              </div>
            )}
          </div>
        )}
        {!showGcConfirm ? (
          <button
            className="btn"
            onClick={() => setShowGcConfirm(true)}
            disabled={!gcPlan?.candidate_objects?.length}
          >
            {t('storage.gcDryRun')}
          </button>
        ) : (
          <div>
            <div style={{ marginBottom: '0.5rem', fontSize: '0.875rem', color: 'var(--status-warning)' }}>
              {t('storage.gcConfirmDelete', { count: gcPlan?.candidate_objects?.length || 0 })}
            </div>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                className="btn btn-primary"
                onClick={() => gcMutation.mutate()}
                disabled={gcMutation.isPending}
              >
                {gcMutation.isPending ? t('storage.gcDeleting') : t('common.confirmDelete')}
              </button>
              <button className="btn" onClick={() => setShowGcConfirm(false)}>{t('common.cancel')}</button>
            </div>
          </div>
        )}
        {gcMutation.isError && (
          <div style={{ color: 'var(--status-failure)', marginTop: '0.5rem', fontSize: '0.875rem' }}>
            {t('common.error')}: {(gcMutation.error as Error)?.message}
          </div>
        )}
        {gcMutation.data && (
          <div style={{ marginTop: '0.5rem', fontSize: '0.875rem', color: 'var(--status-success)' }}>
            {t('storage.gcRemoved', { count: gcMutation.data.removed_count })}
          </div>
        )}
      </div>

      {/* Vacuum Section */}
      <div className="card" style={{ marginBottom: '1rem' }}>
        <div className="card-header">{t('storage.vacuum')}</div>
        <p style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', marginBottom: '0.75rem' }}>
          {t('storage.vacuumDesc')}
        </p>
        {!showVacuumConfirm ? (
          <button className="btn" onClick={() => setShowVacuumConfirm(true)}>
            {t('storage.vacuumButton')}
          </button>
        ) : (
          <div>
            <div style={{ marginBottom: '0.5rem', fontSize: '0.875rem' }}>
              {t('storage.vacuumConfirm')}
            </div>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                className="btn btn-primary"
                onClick={() => vacuumMutation.mutate()}
                disabled={vacuumMutation.isPending}
              >
                {vacuumMutation.isPending ? t('storage.vacuuming') : t('storage.vacuumConfirmButton')}
              </button>
              <button className="btn" onClick={() => setShowVacuumConfirm(false)}>{t('common.cancel')}</button>
            </div>
          </div>
        )}
        {vacuumMutation.isError && (
          <div style={{ color: 'var(--status-failure)', marginTop: '0.5rem', fontSize: '0.875rem' }}>
            {t('common.error')}: {(vacuumMutation.error as Error)?.message}
          </div>
        )}
        {vacuumMutation.data && (
          <div style={{ marginTop: '0.5rem', fontSize: '0.875rem', color: 'var(--status-success)' }}>
            {t('storage.vacuumFreed', { size: `${((vacuumMutation.data.freed_bytes || 0) / 1024).toFixed(1)} KB` })}
          </div>
        )}
      </div>

      {/* Orphan Report */}
      {orphans && (
        <div className="card">
          <div className="card-header">{t('storage.orphanReport')}</div>
          <div style={{ fontSize: '0.875rem' }}>
            <div>{t('storage.unreferencedObjects')} {orphans.unreferenced_objects?.length || 0}</div>
            <div>{t('storage.missingObjects')} {orphans.missing_objects?.length || 0}</div>
            <div>{t('storage.orphanArtifacts')} {orphans.orphan_artifact_records?.length || 0}</div>
            <div>{t('storage.orphanLogRefs')} {orphans.orphan_log_references?.length || 0}</div>
            <div>{t('storage.staleTempObjects')} {orphans.stale_temporary_objects?.length || 0}</div>
            <div style={{ fontWeight: 600, marginTop: '0.5rem' }}>
              {t('storage.totalIssues')} {orphans.summary?.total_issues || 0}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
