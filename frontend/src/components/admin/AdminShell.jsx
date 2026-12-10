import { useEffect, useState } from 'react'
import Sidebar from '../Sidebar'
import ThemeToggle from '../shared/ThemeToggle'
import Toast, { useToast } from './Toast'
import AdminDashboard from './views/AdminDashboard'
import AdminFilieres from './views/AdminFilieres'
import AdminDocuments from './views/AdminDocuments'
import AdminRagStatus from './views/AdminRagStatus'
import CandidateTable from './CandidateTable'
import { api } from '../../api'
import './admin.css'

const ADMIN_NAV = [
  { id: 'dashboard',    label: "Vue d'ensemble",     icon: 'home'   },
  { id: 'filieres',     label: 'Filières & Parcours', icon: 'layers' },
  { id: 'documents',    label: 'Documents RAG',        icon: 'file'   },
  { id: 'rag',          label: 'Statut RAG & Éval.',   icon: 'spark'  },
  { id: 'candidatures', label: 'Candidatures',          icon: 'check'  },
]

const VIEW_TITLES = {
  dashboard:    "Vue d'ensemble",
  filieres:     'Filières & Parcours',
  documents:    'Documents RAG',
  rag:          'Statut RAG & Évaluation',
  candidatures: 'Candidatures',
}

function AdminCandidatures({ addToast }) {
  const [applications, setApplications] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.applications()
      .then(setApplications)
      .catch(() => setApplications([]))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="loading" role="status" aria-live="polite">
        <span />Chargement des candidatures…
      </div>
    )
  }

  return (
    <div className="admin-view-enter">
      <div className="admin-topbar">
        <h2 className="admin-topbar-title">Candidatures reçues</h2>
        <div className="admin-topbar-actions">
          <span style={{ fontSize: '0.8rem', color: 'var(--muted)' }}>
            {applications.length} candidature{applications.length !== 1 ? 's' : ''}
          </span>
        </div>
      </div>
      <div className="panel" style={{ padding: '1rem' }}>
        <CandidateTable applications={applications} />
      </div>
    </div>
  )
}

export default function AdminShell({ user, theme, toggle, logout }) {
  const [view, setView] = useState('dashboard')
  const [collapsed, setCollapsed] = useState(() => window.innerWidth < 1024)
  const { toasts, addToast, dismiss } = useToast()

  function renderView() {
    switch (view) {
      case 'dashboard':    return <AdminDashboard addToast={addToast} onNavigate={setView} />
      case 'filieres':     return <AdminFilieres addToast={addToast} />
      case 'documents':    return <AdminDocuments addToast={addToast} />
      case 'rag':          return <AdminRagStatus addToast={addToast} />
      case 'candidatures': return <AdminCandidatures addToast={addToast} />
      default:             return <AdminDashboard addToast={addToast} />
    }
  }

  return (
    <div className="admin-layout app-shell">
      <Sidebar
        items={ADMIN_NAV}
        activeView={view}
        onNavigate={setView}
        onLogout={logout}
        collapsed={collapsed}
        onCollapseChange={setCollapsed}
        sectionLabel="ESPACE ADMIN"
      />

      <div className="admin-workspace">
        {/* Page header */}
        <div className="admin-shell-header">
          <h1 className="admin-shell-page-title">{VIEW_TITLES[view] ?? 'Administration'}</h1>
          <div className="admin-shell-actions">
            <ThemeToggle theme={theme} onToggle={toggle} />
            <button className="icon-button" aria-label="Notifications">
              🔔
            </button>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span className="admin-avatar" aria-hidden="true">
                {user?.full_name?.slice(0, 1).toUpperCase() || 'A'}
              </span>
              <span style={{ fontSize: '0.875rem', fontWeight: 600, color: 'var(--ink)' }}>
                {user?.full_name?.split(' ')[0] || 'Admin'}
              </span>
              <span style={{ fontSize: '0.75rem', color: 'var(--muted)' }}>
                {user?.role?.replace('_', ' ')}
              </span>
            </div>
          </div>
        </div>

        {/* Vue active */}
        {renderView()}
      </div>

      {/* Toast notifications */}
      <Toast toasts={toasts} onDismiss={dismiss} />
    </div>
  )
}
