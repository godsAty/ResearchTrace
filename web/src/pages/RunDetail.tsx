import { useState, useEffect, useCallback, useRef } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'
import { MetricCard } from '../components/MetricCard'
import { ArtifactPreview } from '../components/ArtifactPreview'
import { LogViewer } from '../components/LogViewer'
import { formatChangeType, formatDateTime, formatNoteKind, useTranslation } from '../i18n'

export function RunDetail() {
  const { t, locale } = useTranslation()
  const { runId } = useParams<{ runId: string }>()
  const [activeTab, setActiveTab] = useState('summary')
  const [logStream, setLogStream] = useState<'stdout' | 'stderr'>('stdout')
  const [logOffset, setLogOffset] = useState(0)
  const [logLines, setLogLines] = useState<string[]>([])
  const [logTail, setLogTail] = useState(false)
  const [logSearch, setLogSearch] = useState<string | undefined>()
  const [newNote, setNewNote] = useState('')
  const [newTag, setNewTag] = useState('')
  const queryClient = useQueryClient()
  const abortControllerRef = useRef<AbortController | null>(null)

  const { data: run, isLoading, error } = useQuery({
    queryKey: ['run', runId],
    queryFn: () => api.getRun(runId!),
    enabled: !!runId,
  })

  // Log query with pagination, tail, search support
  const logQuery = useQuery({
    queryKey: ['run-logs', runId, logStream, logOffset, logTail, logSearch],
    queryFn: async () => {
      // Cancel previous request
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
      }
      abortControllerRef.current = new AbortController()

      const params: Record<string, string | number> = { stream: logStream }
      if (logTail) {
        params.tail = 1000
      } else {
        params.offset = logOffset
        params.limit = 1000
      }
      if (logSearch) {
        params.search = logSearch
      }

      return api.getRunLogs(runId!, params)
    },
    enabled: !!runId && activeTab === 'logs',
    refetchInterval: run?.status === 'running' && activeTab === 'logs' ? 2000 : false,
  })

  // Update log lines when data changes
  useEffect(() => {
    if (logQuery.data) {
      if (logOffset === 0 || logTail) {
        setLogLines(logQuery.data.lines || [])
      } else {
        setLogLines(prev => [...prev, ...(logQuery.data.lines || [])])
      }
    }
  }, [logQuery.data, logOffset, logTail])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
      }
    }
  }, [])

  // Reset logs when stream changes
  useEffect(() => {
    setLogOffset(0)
    setLogLines([])
    setLogTail(false)
    setLogSearch(undefined)
  }, [logStream])

  const handleLoadMore = useCallback(() => {
    if (logQuery.data?.has_more && logQuery.data?.next_offset !== undefined) {
      setLogOffset(logQuery.data.next_offset)
      setLogTail(false)
    }
  }, [logQuery.data])

  const handleTail = useCallback(() => {
    setLogTail(true)
    setLogOffset(0)
  }, [])

  const handleSearch = useCallback((query: string) => {
    setLogSearch(query || undefined)
    setLogOffset(0)
    setLogTail(false)
  }, [])

  const handleClearSearch = useCallback(() => {
    setLogSearch(undefined)
    setLogOffset(0)
  }, [])

  const addNoteMutation = useMutation({
    mutationFn: (body: string) => api.addNote(runId!, body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['run', runId] }),
  })

  const deleteNoteMutation = useMutation({
    mutationFn: (noteId: string) => api.deleteNote(noteId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['run', runId] }),
  })

  const addTagMutation = useMutation({
    mutationFn: (tag: string) => api.addTag(runId!, tag),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['run', runId] })
      setNewTag('')
    },
  })

  const removeTagMutation = useMutation({
    mutationFn: (tag: string) => api.removeTag(runId!, tag),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['run', runId] }),
  })

  if (isLoading) return <div className="loading"><div className="spinner" /><span style={{ marginLeft: '0.75rem' }}>{t('common.loading')}</span></div>
  if (error || !run) return <div className="card" style={{ color: 'var(--status-failure)' }}>{t('common.errorLoading')}: {(error as Error)?.message}</div>

  const tabs = ['summary', 'metrics', 'artifacts', 'files', 'logs', 'provenance', 'notes']

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h1 style={{ fontSize: '1.5rem', fontWeight: 700 }}>
          {run.name || `Run ${run.id.slice(0, 8)}`}
        </h1>
        <StatusBadge status={run.status} />
      </div>

      {/* Tabs */}
      <div className="tabs" style={{ marginBottom: '1.5rem' }}>
        {tabs.map(tab => (
          <button
            key={tab}
            className={`tab ${activeTab === tab ? 'active' : ''}`}
            onClick={() => setActiveTab(tab)}
          >
            {t(`run.${tab}`)}
          </button>
        ))}
      </div>

      {/* Summary Tab */}
      {activeTab === 'summary' && (
        <div>
          <div className="card" style={{ marginBottom: '1rem' }}>
            <div className="card-header">{t('run.info')}</div>
            <div style={{ fontSize: '0.875rem' }}>
              <div><span style={{ color: 'var(--text-muted)' }}>{t('run.command')}:</span> <code>{run.display_command || '-'}</code></div>
              <div><span style={{ color: 'var(--text-muted)' }}>{t('run.workingDir')}:</span> <code>{run.cwd || '-'}</code></div>
              <div><span style={{ color: 'var(--text-muted)' }}>{t('run.exitCode')}:</span> {run.exit_code ?? '-'}</div>
              <div><span style={{ color: 'var(--text-muted)' }}>{t('run.duration')}:</span> {run.duration_ms ? `${(run.duration_ms / 1000).toFixed(1)}s` : '-'}</div>
              <div><span style={{ color: 'var(--text-muted)' }}>{t('run.started')}:</span> {run.started_at ? formatDateTime(run.started_at, locale) : '-'}</div>
              <div><span style={{ color: 'var(--text-muted)' }}>{t('run.finished')}:</span> {run.finished_at ? formatDateTime(run.finished_at, locale) : '-'}</div>
            </div>
          </div>
          {run.git && (
            <div className="card">
              <div className="card-header">{t('run.git')}</div>
              <div style={{ fontSize: '0.875rem' }}>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.branch')}:</span> {run.git.branch || '-'}</div>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.commit')}:</span> <code>{run.git.commit_sha?.slice(0, 12) || '-'}</code></div>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.subject')}:</span> {run.git.commit_subject || '-'}</div>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.dirty')}:</span> {run.git.repository_dirty ? t('common.yes') : t('common.no')}</div>
              </div>
            </div>
          )}
          {run.environment && (
            <div className="card">
              <div className="card-header">{t('run.env')}</div>
              <div style={{ fontSize: '0.875rem' }}>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.python')}:</span> {run.environment.python_version?.split(' ')[0] || '-'}</div>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.platform')}:</span> {run.environment.platform || '-'}</div>
                <div><span style={{ color: 'var(--text-muted)' }}>{t('run.architecture')}:</span> {run.environment.architecture || '-'}</div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Metrics Tab */}
      {activeTab === 'metrics' && (
        <div>
          {run.metrics.length === 0 ? (
            <div className="empty-state"><h3>{t('run.noMetrics')}</h3><p>{t('run.noMetricsHint')}</p></div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '0.75rem' }}>
              {run.metrics.map(m => (
                <MetricCard
                  key={m.id}
                  name={m.name}
                  value={m.numeric_value ?? m.text_value ?? '-'}
                  unit={m.unit}
                  sourceType={m.source_type}
                  confidence={m.confidence}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Artifacts Tab */}
      {activeTab === 'artifacts' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {run.artifacts.length === 0 ? (
            <div className="empty-state"><h3>{t('run.noArtifacts')}</h3></div>
          ) : (
            run.artifacts.map(a => <ArtifactPreview key={a.id} artifact={a} />)
          )}
        </div>
      )}

      {/* Files Tab */}
      {activeTab === 'files' && (
        <div>
          {run.file_changes.length === 0 ? (
            <div className="empty-state"><h3>{t('run.noFileChanges')}</h3></div>
          ) : (
            <table>
              <thead>
                <tr><th>{t('run.file')}</th><th>{t('run.change')}</th></tr>
              </thead>
              <tbody>
                {run.file_changes.map(fc => (
                  <tr key={fc.id}>
                    <td style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem' }}>{fc.relative_path}</td>
                    <td>
                      <span style={{ color: fc.change_type === 'created' ? 'var(--status-success)' : fc.change_type === 'deleted' ? 'var(--status-failure)' : 'var(--status-warning)' }}>
                        {formatChangeType(fc.change_type, t)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Logs Tab */}
      {activeTab === 'logs' && (
        <div>
          <div className="tabs" style={{ marginBottom: '1rem' }}>
            <button className={`tab ${logStream === 'stdout' ? 'active' : ''}`} onClick={() => setLogStream('stdout')}>
              {t('run.stdout')}
            </button>
            <button className={`tab ${logStream === 'stderr' ? 'active' : ''}`} onClick={() => setLogStream('stderr')}>
              {t('run.stderr')}
            </button>
          </div>
          <LogViewer
            lines={logLines}
            writing={logQuery.data?.writing}
            finalized={logQuery.data?.finalized}
            hasMore={logQuery.data?.has_more}
            warnings={logQuery.data?.warnings}
            onLoadMore={handleLoadMore}
            onTail={handleTail}
            onSearch={handleSearch}
          />
          {logSearch && (
            <button className="btn" onClick={handleClearSearch} style={{ marginTop: '0.5rem' }}>
              {t('run.clearSearch')}
            </button>
          )}
          {logQuery.isLoading && (
            <div style={{ marginTop: '0.5rem', color: 'var(--text-muted)' }}>{t('run.loadingLogs')}</div>
          )}
          {logQuery.error && (
            <div style={{ marginTop: '0.5rem', color: 'var(--status-failure)' }}>
              {t('run.errorLoadingLogs')}: {(logQuery.error as Error)?.message}
              <button className="btn" onClick={() => logQuery.refetch()} style={{ marginLeft: '0.5rem' }}>{t('common.retry')}</button>
            </div>
          )}
        </div>
      )}

      {/* Provenance Tab */}
      {activeTab === 'provenance' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
          <div className="card">
            <div className="card-header">{t('compare.git')}</div>
            <div style={{ fontSize: '0.875rem' }}>
              <div>{t('run.branch')}: {run.git?.branch || '-'}</div>
              <div>{t('run.commit')}: {run.git?.commit_sha?.slice(0, 12) || '-'}</div>
            </div>
          </div>
          <div className="card">
            <div className="card-header">{t('compare.environment')}</div>
            <div style={{ fontSize: '0.875rem' }}>
              <div>{t('run.python')}: {run.environment?.python_version?.split(' ')[0] || '-'}</div>
              <div>{t('run.platform')}: {run.environment?.platform || '-'}</div>
            </div>
          </div>
        </div>
      )}

      {/* Notes Tab */}
      {activeTab === 'notes' && (
        <div>
          <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem' }}>
            <input
              className="filter-input"
              placeholder={t('run.addNotePlaceholder')}
              value={newNote}
              onChange={e => setNewNote(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && newNote.trim()) {
                  addNoteMutation.mutate(newNote)
                  setNewNote('')
                }
              }}
              style={{ flex: 1 }}
            />
            <button
              className="btn btn-primary"
              onClick={() => {
                if (newNote.trim()) {
                  addNoteMutation.mutate(newNote)
                  setNewNote('')
                }
              }}
              disabled={!newNote.trim()}
            >
              {t('common.addNote')}
            </button>
          </div>
          {run.notes.length === 0 ? (
            <div className="empty-state"><h3>{t('run.noNotes')}</h3></div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {run.notes.map(note => (
                <div key={note.id} className="card" style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.25rem' }}>
                      {formatNoteKind(note.kind, t)} · {formatDateTime(note.created_at, locale)}
                    </div>
                    <div>{note.body}</div>
                  </div>
                  <button className="btn" onClick={() => deleteNoteMutation.mutate(note.id)} style={{ fontSize: '0.75rem' }}>{t('common.delete')}</button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Tags */}
      <div style={{ marginTop: '1.5rem' }}>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <input
            className="filter-input"
            placeholder={t('run.addTagPlaceholder')}
            value={newTag}
            onChange={e => setNewTag(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && newTag.trim()) {
                addTagMutation.mutate(newTag)
              }
            }}
            style={{ maxWidth: 200 }}
          />
          <button
            className="btn"
            onClick={() => {
              if (newTag.trim()) {
                addTagMutation.mutate(newTag)
              }
            }}
            disabled={!newTag.trim()}
          >
            {t('common.addTag')}
          </button>
        </div>
        {run.tags.length > 0 && (
          <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem', flexWrap: 'wrap' }}>
            {run.tags.map(tag => (
              <span key={tag} className="tag" style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
                {tag}
                <button
                  onClick={() => removeTagMutation.mutate(tag)}
                  style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, color: 'var(--text-muted)' }}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
