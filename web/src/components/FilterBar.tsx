import { useState } from 'react'
import { useTranslation } from '../i18n'

interface FilterBarProps {
  onFilterChange: (filters: { status?: string; tag?: string; search?: string }) => void
}

export function FilterBar({ onFilterChange }: FilterBarProps) {
  const { t } = useTranslation()
  const [status, setStatus] = useState('')
  const [tag, setTag] = useState('')
  const [search, setSearch] = useState('')

  const handleChange = (updates: Partial<{ status: string; tag: string; search: string }>) => {
    const newFilters = { status, tag, search, ...updates }
    if ('status' in updates) setStatus(updates.status!)
    if ('tag' in updates) setTag(updates.tag!)
    if ('search' in updates) setSearch(updates.search!)
    onFilterChange(newFilters)
  }

  return (
    <div className="filter-bar">
      <select
        className="filter-input"
        value={status}
        onChange={e => handleChange({ status: e.target.value })}
      >
        <option value="">{t('filter.allStatuses')}</option>
        <option value="succeeded">{t('filter.succeeded')}</option>
        <option value="failed">{t('filter.failed')}</option>
        <option value="running">{t('filter.running')}</option>
        <option value="interrupted">{t('filter.interrupted')}</option>
        <option value="abandoned">{t('filter.abandoned')}</option>
      </select>
      <input
        className="filter-input"
        placeholder={t('filter.tagPlaceholder')}
        value={tag}
        onChange={e => handleChange({ tag: e.target.value })}
      />
      <input
        className="filter-input"
        placeholder={t('filter.searchPlaceholder')}
        value={search}
        onChange={e => handleChange({ search: e.target.value })}
      />
    </div>
  )
}
