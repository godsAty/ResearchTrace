interface ArtifactPreviewProps {
  artifact: {
    id: string
    original_relative_path: string
    artifact_kind: string
    size_bytes: number
  }
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function ArtifactPreview({ artifact }: ArtifactPreviewProps) {
  return (
    <div className="card" style={{ padding: '0.75rem 1rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          <div style={{ fontSize: '0.875rem', fontFamily: 'var(--font-mono)' }}>
            {artifact.original_relative_path}
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.125rem' }}>
            {artifact.artifact_kind} · {formatSize(artifact.size_bytes)}
          </div>
        </div>
      </div>
    </div>
  )
}
