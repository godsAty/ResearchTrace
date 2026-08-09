import { formatStatus, useTranslation } from '../i18n'

interface StatusBadgeProps {
  status: string
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const { t } = useTranslation()
  return (
    <span className={`status-badge status-${status}`}>
      {formatStatus(status, t)}
    </span>
  )
}
