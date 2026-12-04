import { useEffect, useState } from 'react'
import { api } from '../../../api'
import KpiCard from '../KpiCard'
import PageHeader from '../../shared/PageHeader'
import ChartPlaceholder from '../../charts/ChartPlaceholder'
// ChartPlaceholder signature: { title, description }
import CandidateTable from '../CandidateTable'
import '../admin.css'

export default function AdminDashboard({ addToast, onNavigate }) {
  const [filieres, setFilieres] = useState([])
  const [documents, setDocuments] = useState([])
  const [dashData, setDashData] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    Promise.all([
      api.filieres(),
      api.dashboard(),
      api.adminRagDocuments(),
    ]).then(([fils, dash, docs]) => {
      if (!active) return
      setFilieres(Array.isArray(fils) ? fils : [])
      setDashData(dash)
      setDocuments(Array.isArray(docs) ? docs : [])
    }).catch(err => {
      if (!active) return
      addToast?.(err.message || 'Impossible de charger les données du tableau de bord.', 'error')
      setFilieres([])
      setDashData({ applications: [], total_applications: 0, status_counts: {} })
      setDocuments([])
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [addToast])

  // Derive stats
  const totalOptions = filieres.reduce((acc, f) => acc + (f.option_count ?? 0), 0)
  const totalDocs = filieres.reduce((acc, f) => acc + (f.doc_count ?? 0), 0)

  const recentDocs = [...documents]
    .sort((a, b) => String(b.date_ajout || '').localeCompare(String(a.date_ajout || '')))
    .slice(0, 5)

  return (
    <div className="admin-view-enter">
      {/* Hero Banner */}
      <div className="admin-hero">
        <div className="admin-hero-content">
          <div>
            <h1>Tableau de bord Admin</h1>
            <p>Pilotage des filières, documents RAG et candidatures SmartCampus.</p>
            <div className="admin-hero-actions">
              <button
                type="button"
                className="button primary"
                aria-label="Accéder à la gestion des filières"
                onClick={() => onNavigate?.('filieres')}
              >
                Gérer les filières →
              </button>
              <button
                type="button"
                className="button ghost"
                aria-label="Accéder aux documents"
                onClick={() => onNavigate?.('documents')}
              >
                Document
              </button>
            </div>
          </div>
          <div style={{ textAlign: 'right', flexShrink: 0 }}>
            <div style={{ fontSize: '3rem', opacity: 0.7 }}>🎓</div>
            <p style={{ color: 'rgba(255,255,255,0.7)', fontSize: '0.75rem', marginTop: '0.25rem' }}>
              IIT × ISB · Sfax
            </p>
          </div>
        </div>
      </div>

      {/* KPIs */}
      <div className="admin-kpis-grid">
        <KpiCard
          label="Filières"
          value={loading ? '…' : filieres.length}
          detail="Toutes filières confondues"
        />
        <KpiCard
          label="Orientations & options"
          value={loading ? '…' : totalOptions}
          detail="Parcours proposés"
        />
        <KpiCard
          label="Documents"
          value={loading ? '…' : totalDocs}
          detail="Indexés dans la base de connaissances"
        />
      </div>

      {/* Chart */}
      <div className="chart-placeholder-admin">
        <PageHeader
          eyebrow="VISUALISATION"
          title="Documents par filière"
          description="Répartition des documents RAG indexés par filière et catégorie."
        />
        <ChartPlaceholder
          title="Documents par filière"
          description={`${filieres.map(f => `${f.label}: ${f.doc_count ?? 0} doc(s)`).join(' · ') || 'Aucune donnée disponible'}`}
        />
      </div>

      {/* Recent docs */}
      <div className="admin-section">
        <div className="admin-section-header">
          <h3>Derniers documents ajoutés</h3>
          <span style={{ fontSize: '0.75rem', color: 'var(--muted)' }}>{recentDocs.length} récents</span>
        </div>
        <div className="recent-docs-list">
          {recentDocs.length === 0 && <p className="muted">Aucun document enregistré.</p>}
          {recentDocs.map(doc => (
            <div key={doc.id} className="recent-doc-item">
              <span style={{ fontSize: '1rem' }}>📄</span>
              <span className="recent-doc-item-title">{doc.titre}</span>
              <span className="recent-doc-item-meta">{doc.filiere}</span>
              <span
                className={`status-badge status-${doc.statut === 'indexé' ? 'success' : doc.statut === 'en cours' ? 'warning' : 'danger'}`}
              >
                {doc.statut}
              </span>
              <span className="recent-doc-item-meta">
                {doc.date_ajout ? new Date(doc.date_ajout).toLocaleDateString('fr-FR') : '—'}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Candidatures */}
      {dashData?.applications?.length > 0 && (
        <div className="admin-section">
          <div className="admin-section-header">
            <h3>Dernières candidatures</h3>
            <span style={{ fontSize: '0.75rem', color: 'var(--muted)' }}>
              Total : {dashData.total_applications}
            </span>
          </div>
          <div className="panel" style={{ padding: '1rem' }}>
            <CandidateTable applications={dashData.applications.slice(0, 5)} />
          </div>
        </div>
      )}
    </div>
  )
}
