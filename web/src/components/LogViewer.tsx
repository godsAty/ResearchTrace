import { useState, useRef } from 'react'
import { Copy, Download, WrapText, Search } from 'lucide-react'
import { useTranslation } from '../i18n'

interface LogViewerProps {
  lines: string[]
  writing?: boolean
  finalized?: boolean
  hasMore?: boolean
  warnings?: string[]
  onLoadMore?: () => void
  onTail?: () => void
  onSearch?: (query: string) => void
}

export function LogViewer({ lines, writing, finalized, hasMore, warnings, onLoadMore, onTail, onSearch }: LogViewerProps) {
  const { t } = useTranslation()
  const [wrap, setWrap] = useState(true)
  const [search, setSearch] = useState('')
  const ref = useRef<HTMLPreElement>(null)

  const filteredLines = search
    ? lines.filter(line => line.toLowerCase().includes(search.toLowerCase()))
    : lines

  const handleCopy = () => {
    navigator.clipboard.writeText(lines.join('\n'))
  }

  const handleDownload = () => {
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'log.txt'
    a.click()
    URL.revokeObjectURL(url)
  }

  const handleSearchSubmit = () => {
    if (onSearch && search) {
      onSearch(search)
    }
  }

  return (
    <div>
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem', alignItems: 'center' }}>
        <div style={{ display: 'flex', flex: 1, gap: '0.25rem' }}>
          <input
            className="filter-input"
            placeholder={t('log.searchPlaceholder')}
            value={search}
            onChange={e => setSearch(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') handleSearchSubmit() }}
            style={{ flex: 1 }}
          />
          {onSearch && (
            <button className="btn" onClick={handleSearchSubmit} title={t('log.searchTitle')}>
              <Search size={14} />
            </button>
          )}
        </div>
        {onTail && (
          <button className="btn" onClick={onTail} title={t('log.tailTitle')}>
            {t('log.tail')}
          </button>
        )}
        <button className="btn" onClick={() => setWrap(!wrap)} title={t('log.toggleWrap')}>
          <WrapText size={14} />
        </button>
        <button className="btn" onClick={handleCopy} title={t('common.copy')}>
          <Copy size={14} />
        </button>
        <button className="btn" onClick={handleDownload} title={t('common.download')}>
          <Download size={14} />
        </button>
      </div>

      {/* Status indicators */}
      <div style={{ display: 'flex', gap: '0.75rem', marginBottom: '0.5rem', fontSize: '0.75rem' }}>
        {writing && (
          <span style={{ color: 'var(--status-warning)' }}>
            {t('log.writing')}
          </span>
        )}
        {finalized && (
          <span style={{ color: 'var(--status-success)' }}>
            {t('log.finalized')}
          </span>
        )}
        {hasMore && onLoadMore && (
          <button className="btn" onClick={onLoadMore} style={{ fontSize: '0.75rem', padding: '0.125rem 0.5rem' }}>
            {t('log.loadMore')}
          </button>
        )}
      </div>

      {/* Warnings */}
      {warnings && warnings.length > 0 && (
        <div style={{ fontSize: '0.75rem', color: 'var(--status-warning)', marginBottom: '0.5rem' }}>
          {warnings.map((w, i) => (
            <div key={i}>{t('log.warningPrefix')} {w}</div>
          ))}
        </div>
      )}

      {/* Log content */}
      <pre
        ref={ref}
        className="log-viewer"
        style={{ whiteSpace: wrap ? 'pre-wrap' : 'pre', maxHeight: '600px', overflow: 'auto' }}
      >
        {filteredLines.length > 0 ? filteredLines.join('\n') : t('log.empty')}
      </pre>

      {/* Line count */}
      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
        {t('log.lineCount', { count: filteredLines.length })}
        {search && ` ${t('log.filteredFrom', { total: lines.length })}`}
      </div>
    </div>
  )
}
