import { useState, useRef, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { useTranslation } from '../i18n'

type ReportFormat = 'markdown' | 'json' | 'html'

export function Reports() {
  const { t } = useTranslation()
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [format, setFormat] = useState<ReportFormat>('markdown')
  const [generated, setGenerated] = useState(false)
  const [copyStatus, setCopyStatus] = useState('')
  const [htmlBlobUrl, setHtmlBlobUrl] = useState<string | null>(null)
  const blobUrlRef = useRef<string | null>(null)

  // Clean up blob URL on unmount
  useEffect(() => {
    return () => {
      if (blobUrlRef.current) {
        if (typeof URL.revokeObjectURL === 'function') {
          URL.revokeObjectURL(blobUrlRef.current)
        }
        blobUrlRef.current = null
      }
    }
  }, [])

  const { data: report, isLoading, error, refetch } = useQuery({
    queryKey: ['report', fromDate, toDate, format],
    queryFn: () => api.getWeeklyReport({
      from: fromDate || undefined,
      to: toDate || undefined,
      format,
    }),
    enabled: generated,
  })

  // Create preview URLs after commit; cleanup handles content/format changes and unmount.
  useEffect(() => {
    if (format !== 'html' || !report?.content || typeof URL.createObjectURL !== 'function') {
      setHtmlBlobUrl(null)
      return
    }

    const blob = new Blob([report.content], { type: 'text/html' })
    const url = URL.createObjectURL(blob)
    setHtmlBlobUrl(url)

    return () => {
      if (typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(url)
      }
    }
  }, [report?.content, format])

  const handleGenerate = () => {
    setGenerated(true)
    setCopyStatus('')
  }

  const handleCopy = async () => {
    if (!report) return
    try {
      await navigator.clipboard.writeText(report.content)
      setCopyStatus(t('reports.copied'))
      setTimeout(() => setCopyStatus(''), 2000)
    } catch {
      setCopyStatus(t('reports.copyFailed'))
    }
  }

  const handleDownload = () => {
    if (!report) return
    const extensions: Record<ReportFormat, string> = {
      markdown: '.md',
      json: '.json',
      html: '.html',
    }
    const mimeTypes: Record<ReportFormat, string> = {
      markdown: 'text/markdown',
      json: 'application/json',
      html: 'text/html',
    }
    const blob = new Blob([report.content], { type: mimeTypes[format] })
    if (typeof URL.createObjectURL !== 'function') return
    const url = URL.createObjectURL(blob)

    // Clean up previous blob URL
    if (blobUrlRef.current && typeof URL.revokeObjectURL === 'function') {
      URL.revokeObjectURL(blobUrlRef.current)
    }
    blobUrlRef.current = url

    const a = document.createElement('a')
    a.href = url
    a.download = `weekly-report${extensions[format]}`
    a.click()
  }

  const renderContent = () => {
    if (!report) return null

    if (format === 'json') {
      try {
        const parsed = JSON.parse(report.content)
        return (
          <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontFamily: 'var(--font-mono)', fontSize: '0.8rem', lineHeight: 1.5, maxHeight: '600px', overflow: 'auto' }}>
            {JSON.stringify(parsed, null, 2)}
          </pre>
        )
      } catch {
        return (
          <div style={{ color: 'var(--status-failure)' }}>
            {t('reports.invalidJson')}
          </div>
        )
      }
    }

    if (format === 'html') {
      if (!htmlBlobUrl) return null
      return (
        <iframe
          src={htmlBlobUrl}
          sandbox="allow-same-origin"
          style={{ width: '100%', height: '500px', border: '1px solid var(--border)', borderRadius: '4px' }}
          title={t('reports.htmlPreview')}
        />
      )
    }

    // Markdown
    return (
      <pre style={{ margin: 0, whiteSpace: 'pre-wrap', fontFamily: 'var(--font-sans)', fontSize: '0.875rem', lineHeight: 1.7 }}>
        {report.content}
      </pre>
    )
  }

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('reports.weekly')}
      </h1>

      {/* Controls */}
      <div style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
        <div>
          <label htmlFor="reports-from-date" style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.25rem' }}>{t('reports.from')}</label>
          <input id="reports-from-date" className="filter-input" type="date" value={fromDate} onChange={e => setFromDate(e.target.value)} />
        </div>
        <div>
          <label htmlFor="reports-to-date" style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.25rem' }}>{t('reports.to')}</label>
          <input id="reports-to-date" className="filter-input" type="date" value={toDate} onChange={e => setToDate(e.target.value)} />
        </div>
        <div>
          <label style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.25rem' }}>{t('reports.format')}</label>
          <select className="filter-input" value={format} onChange={e => setFormat(e.target.value as ReportFormat)}>
            <option value="markdown">Markdown</option>
            <option value="json">JSON</option>
            <option value="html">HTML</option>
          </select>
        </div>
        <button className="btn btn-primary" onClick={handleGenerate}>
          {t('reports.generate')}
        </button>
        {report && (
          <>
            <button className="btn" onClick={handleCopy}>
              {t('common.copy')}
            </button>
            <button className="btn" onClick={handleDownload}>
              {t('common.download')}
            </button>
            {copyStatus && <span style={{ fontSize: '0.75rem', color: 'var(--status-success)' }}>{copyStatus}</span>}
          </>
        )}
      </div>

      {/* Loading */}
      {isLoading && (
        <div className="loading">
          <div className="spinner" />
          <span style={{ marginLeft: '0.75rem' }}>{t('reports.generating')}</span>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="card" style={{ borderColor: 'var(--status-failure)' }}>
          <div style={{ color: 'var(--status-failure)', marginBottom: '0.5rem' }}>
            {t('reports.error')}
          </div>
          <div style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            {(error as Error)?.message || t('common.error')}
          </div>
          <button className="btn" onClick={() => refetch()} style={{ marginTop: '0.5rem' }}>
            {t('reports.retry')}
          </button>
        </div>
      )}

      {/* Content */}
      {!isLoading && !error && report && (
        <div className="card">
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.5rem' }}>
            {t('reports.formatInfo', { format: report.format, from: report.start_date?.slice(0, 10) || '', to: report.end_date?.slice(0, 10) || '' })}
          </div>
          {renderContent()}
        </div>
      )}

      {/* Empty state */}
      {!report && !isLoading && !error && (
        <div className="empty-state">
          <h3>{t('reports.noReport')}</h3>
          <p>{t('reports.noReportHint')}</p>
        </div>
      )}
    </div>
  )
}
