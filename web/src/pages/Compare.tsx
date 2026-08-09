import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { CompareTable } from '../components/CompareTable'
import { EmptyState } from '../components/EmptyState'
import { formatChangeType, formatStatus, useTranslation } from '../i18n'

export function Compare() {
  const { t } = useTranslation()
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [inputValue, setInputValue] = useState('')
  const [hideSame, setHideSame] = useState(false)
  const [expandedSections, setExpandedSections] = useState<Set<string>>(new Set())

  const { data: runsList } = useQuery({
    queryKey: ['runs'],
    queryFn: () => api.getRuns({ limit: 100 }),
  })

  const { data: compareData, isLoading, error } = useQuery({
    queryKey: ['compare', selectedIds],
    queryFn: () => api.compareRuns(selectedIds),
    enabled: selectedIds.length >= 2,
  })

  const addId = () => {
    const id = inputValue.trim()
    if (id && !selectedIds.includes(id) && selectedIds.length < 4) {
      setSelectedIds([...selectedIds, id])
      setInputValue('')
    }
  }

  const swapRuns = () => {
    if (selectedIds.length >= 2) {
      setSelectedIds([selectedIds[1], selectedIds[0], ...selectedIds.slice(2)])
    }
  }

  const toggleSection = (section: string) => {
    const next = new Set(expandedSections)
    if (next.has(section)) {
      next.delete(section)
    } else {
      next.add(section)
    }
    setExpandedSections(next)
  }

  const renderDiffSection = (title: string, diff: any, key: string) => {
    if (!diff) return null
    if (hideSame && diff.status === 'same') return null

    const isExpanded = expandedSections.has(key) || diff.status !== 'same'

    return (
      <div className="card" style={{ marginBottom: '0.5rem' }}>
        <div
          style={{ display: 'flex', justifyContent: 'space-between', cursor: 'pointer' }}
          onClick={() => toggleSection(key)}
        >
          <div style={{ fontWeight: 600 }}>{title}</div>
          <div style={{
            fontSize: '0.75rem',
            padding: '0.125rem 0.5rem',
            borderRadius: '4px',
            background: diff.status === 'same' ? 'var(--status-success-bg)' :
              diff.status === 'changed' ? 'var(--status-warning-bg)' : 'var(--status-failure-bg)',
            color: diff.status === 'same' ? 'var(--status-success)' :
              diff.status === 'changed' ? 'var(--status-warning)' : 'var(--status-failure)',
          }}>
            {formatChangeType(diff.status, t)}
          </div>
        </div>
        {isExpanded && diff.details && (
          <div style={{ marginTop: '0.5rem', fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            {diff.details}
          </div>
        )}
        {isExpanded && diff.left && (
          <div style={{ marginTop: '0.5rem', fontSize: '0.875rem' }}>
            <div style={{ color: 'var(--text-muted)' }}>{t('compare.left')}:</div>
            <pre style={{ fontSize: '0.75rem', overflow: 'auto' }}>{JSON.stringify(diff.left, null, 2)}</pre>
          </div>
        )}
        {isExpanded && diff.right && (
          <div style={{ marginTop: '0.5rem', fontSize: '0.875rem' }}>
            <div style={{ color: 'var(--text-muted)' }}>{t('compare.right')}:</div>
            <pre style={{ fontSize: '0.75rem', overflow: 'auto' }}>{JSON.stringify(diff.right, null, 2)}</pre>
          </div>
        )}
      </div>
    )
  }

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('compare.title')}
      </h1>

      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <input
          className="filter-input"
          placeholder={t('compare.enterRunId')}
          value={inputValue}
          onChange={e => setInputValue(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter') addId() }}
        />
        <button className="btn btn-primary" onClick={addId} disabled={selectedIds.length >= 4}>
          {t('compare.addRun')}
        </button>
        {selectedIds.length >= 2 && (
          <button className="btn" onClick={swapRuns}>{t('compare.swap')}</button>
        )}
      </div>

      {/* Quick select from recent runs */}
      {runsList && runsList.runs.length > 0 && (
        <div style={{ marginBottom: '1.5rem' }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.5rem' }}>{t('compare.quickSelect')}</div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            {runsList.runs.slice(0, 10).map(run => (
              <button
                key={run.id}
                className={`btn ${selectedIds.includes(run.id) ? 'btn-primary' : ''}`}
                onClick={() => {
                  if (selectedIds.includes(run.id)) {
                    setSelectedIds(selectedIds.filter(id => id !== run.id))
                  } else if (selectedIds.length < 4) {
                    setSelectedIds([...selectedIds, run.id])
                  }
                }}
                style={{ fontSize: '0.75rem', fontFamily: 'var(--font-mono)' }}
              >
                {run.id.slice(0, 8)} ({formatStatus(run.status, t)})
              </button>
            ))}
          </div>
        </div>
      )}

      {selectedIds.length > 0 && (
        <div style={{ marginBottom: '1rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <span style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>{t('compare.selected')}</span>
          {selectedIds.map((id, i) => (
            <span key={id} style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', background: i === 0 ? 'var(--accent-light)' : 'var(--status-warning-bg)', padding: '0.125rem 0.5rem', borderRadius: '4px' }}>
              <span aria-label={i === 0 ? t('compare.leftAccessible') : i === 1 ? t('compare.rightAccessible') : undefined}>
                {i === 0 ? 'L' : i === 1 ? 'R' : i}
              </span>: {id.slice(0, 8)}
              <button onClick={() => setSelectedIds(selectedIds.filter(i => i !== id))} style={{ marginLeft: 4, background: 'none', border: 'none', cursor: 'pointer', color: 'var(--accent)' }}>×</button>
            </span>
          ))}
          <button className="btn" onClick={() => setSelectedIds([])} style={{ fontSize: '0.75rem' }}>{t('compare.clearAll')}</button>
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', fontSize: '0.75rem', marginLeft: 'auto' }}>
            <input type="checkbox" checked={hideSame} onChange={e => setHideSame(e.target.checked)} />
            {t('compare.hideSame')}
          </label>
        </div>
      )}

      {isLoading && <div className="loading"><div className="spinner" /></div>}
      {error && <div className="card" style={{ color: 'var(--status-failure)' }}>{t('compare.error')}: {(error as Error)?.message}</div>}

      {selectedIds.length < 2 && !isLoading && (
        <EmptyState title={t('compare.select')} message={t('compare.selectHint')} />
      )}

      {compareData && compareData.runs.length >= 2 && (
        <>
          <CompareTable runs={compareData.runs} />

          {compareData.comparison && (
            <div style={{ marginTop: '1.5rem' }}>
              <h2 style={{ fontSize: '1.125rem', fontWeight: 600, marginBottom: '1rem' }}>{t('compare.structured')}</h2>

              {renderDiffSection(t('compare.command'), compareData.comparison.command_diff, 'command')}
              {renderDiffSection(t('compare.git'), compareData.comparison.git_diff, 'git')}
              {renderDiffSection(t('compare.environment'), compareData.comparison.environment_diff, 'env')}
              {renderDiffSection(t('compare.resources'), compareData.comparison.resource_diff, 'resource')}

              {/* Scalar Metrics */}
              {compareData.comparison.scalar_metric_diff && compareData.comparison.scalar_metric_diff.length > 0 && (
                <div className="card" style={{ marginBottom: '0.5rem' }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>{t('compare.scalarMetrics')}</div>
                  <table style={{ width: '100%', fontSize: '0.875rem' }}>
                    <thead>
                      <tr>
                        <th style={{ textAlign: 'left' }}>{t('compare.metric')}</th>
                        <th style={{ textAlign: 'left' }}>{t('compare.status')}</th>
                        <th style={{ textAlign: 'right' }}>{t('compare.left')}</th>
                        <th style={{ textAlign: 'right' }}>{t('compare.right')}</th>
                        <th style={{ textAlign: 'right' }}>{t('compare.delta')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {compareData.comparison.scalar_metric_diff
                        .filter(d => !hideSame || d.status !== 'same')
                        .map(d => (
                          <tr key={d.key}>
                            <td>{d.name}</td>
                            <td>
                              <span style={{
                                color: d.status === 'same' ? 'var(--status-success)' :
                                  d.status === 'changed' ? 'var(--status-warning)' : 'var(--status-failure)',
                              }}>
                                {formatChangeType(d.status, t)}
                              </span>
                            </td>
                            <td style={{ textAlign: 'right' }}>{d.left_value ?? '-'}</td>
                            <td style={{ textAlign: 'right' }}>{d.right_value ?? '-'}</td>
                            <td style={{ textAlign: 'right' }}>{d.delta !== null ? d.delta : '-'}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Series Metrics */}
              {compareData.comparison.series_diff && compareData.comparison.series_diff.length > 0 && (
                <div className="card" style={{ marginBottom: '0.5rem' }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>{t('compare.seriesMetrics')}</div>
                  {compareData.comparison.series_diff
                    .filter(d => !hideSame || d.status !== 'same')
                    .map(d => (
                      <div key={d.key} style={{ marginBottom: '0.5rem', padding: '0.5rem', background: 'var(--bg-secondary)', borderRadius: '4px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                          <span style={{ fontWeight: 500 }}>{d.name}</span>
                          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{formatChangeType(d.status, t)}</span>
                        </div>
                        {d.aligned_points && d.aligned_points.length > 0 && (
                          <div style={{ marginTop: '0.5rem', fontSize: '0.75rem' }}>
                            <div>
                              {t('compare.points')}: {t('compare.alignedPoints', { count: d.aligned_points.length })},{' '}
                              {t('compare.leftOnlyPoints', { count: d.left_only_points?.length || 0 })},{' '}
                              {t('compare.rightOnlyPoints', { count: d.right_only_points?.length || 0 })}
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                </div>
              )}

              {/* Conflicts */}
              {compareData.comparison.conflict_diff && compareData.comparison.conflict_diff.length > 0 && (
                <div className="card" style={{ marginBottom: '0.5rem' }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>{t('compare.conflicts')}</div>
                  <div style={{ fontSize: '0.875rem' }}>{t('compare.conflictCount', { count: compareData.comparison.conflict_diff.length })}</div>
                </div>
              )}

              {/* Files */}
              {compareData.comparison.file_diff && compareData.comparison.file_diff.length > 0 && (
                <div className="card" style={{ marginBottom: '0.5rem' }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>{t('compare.fileChanges')}</div>
                  <div style={{ fontSize: '0.875rem' }}>
                    {compareData.comparison.file_diff.filter(f => !hideSame || f.status !== 'same').map(f => (
                      <div key={f.path} style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <code>{f.path}</code>
                        <span style={{ color: f.status === 'added' ? 'var(--status-success)' : f.status === 'removed' ? 'var(--status-failure)' : 'var(--text-muted)' }}>
                          {formatChangeType(f.status, t)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Artifacts */}
              {compareData.comparison.artifact_diff && compareData.comparison.artifact_diff.length > 0 && (
                <div className="card" style={{ marginBottom: '0.5rem' }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.5rem' }}>{t('compare.artifacts')}</div>
                  <div style={{ fontSize: '0.875rem' }}>
                    {compareData.comparison.artifact_diff.filter(a => !hideSame || a.status !== 'same').map(a => (
                      <div key={a.path} style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <code>{a.path}</code>
                        <span>{formatChangeType(a.status, t)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Warnings */}
              {compareData.comparison.warnings && compareData.comparison.warnings.length > 0 && (
                <div className="card" style={{ marginBottom: '0.5rem', borderColor: 'var(--status-warning)' }}>
                  <div style={{ fontWeight: 600, marginBottom: '0.5rem', color: 'var(--status-warning)' }}>{t('compare.warnings')}</div>
                  {compareData.comparison.warnings.map((w, i) => (
                    <div key={i} style={{ fontSize: '0.875rem' }}>{w}</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}
