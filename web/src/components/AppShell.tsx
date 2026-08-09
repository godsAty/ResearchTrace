import { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { LayoutDashboard, GitCompare, FileText, Settings, Activity, Shield, HardDrive, Stethoscope, FolderTree, Lightbulb, AlertTriangle } from 'lucide-react'
import { ThemeSwitcher } from './ThemeSwitcher'
import { LanguageSwitcher } from './LanguageSwitcher'
import { useTranslation } from '../i18n'

interface AppShellProps {
  children: ReactNode
}

export function AppShell({ children }: AppShellProps) {
  const { t } = useTranslation()

  const navItems = [
    { path: '/', label: t('nav.dashboard'), icon: LayoutDashboard },
    { path: '/compare', label: t('nav.compare'), icon: GitCompare },
    { path: '/reports', label: t('nav.reports'), icon: FileText },
    { path: '/doctor', label: t('nav.doctor'), icon: Stethoscope },
    { path: '/groups', label: t('nav.groups'), icon: FolderTree },
    { path: '/decisions', label: t('nav.decisions'), icon: Lightbulb },
    { path: '/failures', label: t('nav.failures'), icon: AlertTriangle },
    { path: '/privacy', label: t('nav.privacy'), icon: Shield },
    { path: '/storage', label: t('nav.storage'), icon: HardDrive },
    { path: '/settings', label: t('nav.settings'), icon: Settings },
  ]

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <h1><Activity size={18} style={{ marginRight: 6, verticalAlign: 'middle' }} />ResearchTrace</h1>
          <div className="tagline">{t('app.tagline')}</div>
        </div>
        <nav>
          {navItems.map(item => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === '/'}
                className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
              >
                <Icon size={16} />
                <span>{item.label}</span>
              </NavLink>
            )
          })}
        </nav>
        <div style={{ position: 'absolute', bottom: '1rem', left: '1.5rem', display: 'flex', gap: '0.5rem' }}>
          <ThemeSwitcher />
          <LanguageSwitcher />
        </div>
      </aside>
      <main className="main-content">
        {children}
      </main>
    </div>
  )
}
