interface MetricCardProps {
  name: string
  value: number | string
  unit?: string | null
  sourceType?: string
  confidence?: number | null
}

export function MetricCard({ name, value, unit, sourceType, confidence }: MetricCardProps) {
  return (
    <div className="card metric-card">
      <div className="card-header">{name}</div>
      <div className="value">{typeof value === 'number' ? value.toFixed(6).replace(/\.?0+$/, '') : value}</div>
      {unit && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{unit}</div>}
      {sourceType && (
        <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
          {sourceType}
          {confidence != null && ` (${Math.round(confidence * 100)}%)`}
        </div>
      )}
    </div>
  )
}
