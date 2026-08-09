import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { useTranslation } from '../i18n'

export function Groups() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [newName, setNewName] = useState('')
  const [newType, setNewType] = useState('custom')

  const { data: groupsResponse, isLoading, error } = useQuery({
    queryKey: ['groups'],
    queryFn: () => api.getGroups(),
  })

  const groups = groupsResponse?.data || groupsResponse || []

  const createMutation = useMutation({
    mutationFn: () => api.createGroup({ name: newName, group_type: newType }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['groups'] })
      setNewName('')
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => {
      if (!window.confirm(t('groups.confirmDelete'))) {
        return Promise.reject(new Error(t('common.cancelled')))
      }
      return api.deleteGroup(id)
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['groups'] }),
  })

  if (isLoading) return <div className="loading"><div className="spinner" /></div>
  if (error) return <div className="error-boundary"><h3>{t('groups.error')}</h3><p>{(error as Error).message}</p></div>

  return (
    <div>
      <h1 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: 700 }}>
        {t('groups.title')}
      </h1>

      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.5rem' }}>
        <input className="filter-input" placeholder={t('groups.namePlaceholder')} value={newName} onChange={e => setNewName(e.target.value)} />
        <select className="filter-input" value={newType} onChange={e => setNewType(e.target.value)} style={{ minWidth: 150 }}>
          <option value="custom">{t('groups.type.custom')}</option>
          <option value="baseline">{t('groups.type.baseline')}</option>
          <option value="ablation">{t('groups.type.ablation')}</option>
          <option value="model_family">{t('groups.type.modelFamily')}</option>
          <option value="dataset">{t('groups.type.dataset')}</option>
          <option value="paper_table">{t('groups.type.paperTable')}</option>
        </select>
        <button className="btn btn-primary" onClick={() => createMutation.mutate()} disabled={!newName.trim()}>{t('groups.create')}</button>
      </div>

      {!(groups as any)?.data?.length && !(Array.isArray(groups) && groups.length) ? (
        <EmptyState title={t('groups.noGroups')} message={t('groups.noGroupsHint')} />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
          {((groups as any)?.data || groups || []).map((g: any) => (
            <div key={g.id} className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <strong>{g.name}</strong>
                <span style={{ marginLeft: '0.5rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>{g.group_type}</span>
                {g.member_count !== undefined && (
                  <span style={{ marginLeft: '0.5rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>{g.member_count} {t('groups.runs')}</span>
                )}
              </div>
              <button className="btn" onClick={() => deleteMutation.mutate(g.id)} style={{ fontSize: '0.75rem' }}>{t('groups.delete')}</button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
