import LoadingState from '../shared/LoadingState'
import EmptyState from '../shared/EmptyState'
import './admin.css'

const STATUS_COLORS = {
  'indexé': 'success',
  'en cours': 'warning',
  'erreur': 'danger',
}

function DocStatusBadge({ status }) {
  const tone = STATUS_COLORS[status] || 'neutral'
  return (
    <span className={`status-badge status-${tone}`} aria-label={`Statut : ${status}`}>
      {status}
    </span>
  )
}

export default function DocumentTable({ documents = [], onView, onEdit, onDownload, onAdd, onDelete, onReindex, loading }) {
  if (loading) return <LoadingState label="Chargement des documents…" />

  if (!documents.length) {
    return (
      <EmptyState
        message="Aucun document trouvé."
        action={onAdd ? 'Ajouter un document' : undefined}
        onAction={onAdd}
      />
    )
  }

  return (
    <div className="docs-table-wrap">
      <table className="docs-table" aria-label="Liste des documents RAG">
        <thead>
          <tr>
            <th scope="col">Document</th>
            <th scope="col">Catégorie</th>
            <th scope="col">Filière</th>
            <th scope="col">Date</th>
            <th scope="col">Statut</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {documents.map(doc => (
            <tr key={doc.id}>
              <td>
                <div className="doc-title">{doc.titre}</div>
                {doc.extrait && (
                  <div className="doc-extrait" title={doc.extrait}>{doc.extrait}</div>
                )}
              </td>
              <td>{doc.categorie || '—'}</td>
              <td style={{ fontSize: '0.8rem', fontFamily: 'var(--mono, monospace)', color: 'var(--muted)' }}>
                {doc.filiere || '—'}
                {doc.option && <span> / {doc.option}</span>}
              </td>
              <td style={{ whiteSpace: 'nowrap', color: 'var(--muted)', fontSize: '0.8rem' }}>
                {doc.date_ajout
                  ? new Date(doc.date_ajout).toLocaleDateString('fr-FR')
                  : '—'}
              </td>
              <td>
                <DocStatusBadge status={doc.statut || 'inconnu'} />
              </td>
              <td>
                <div className="doc-actions">
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Modifier le document ${doc.titre}`}
                    title="Modifier"
                    onClick={() => onEdit?.(doc)}
                  >
                    ✎
                  </button>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Voir le document ${doc.titre}`}
                    title="Voir"
                    onClick={() => onView?.(doc)}
                  >
                    👁
                  </button>
                  {doc.download_url && (
                    <button
                      type="button"
                      className="icon-button"
                      aria-label={`Télécharger le document ${doc.titre}`}
                      title="Télécharger"
                      onClick={() => onDownload?.(doc)}
                    >
                      ↓
                    </button>
                  )}
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Réindexer le document ${doc.titre}`}
                    title="Réindexer"
                    onClick={() => onReindex?.(doc)}
                  >
                    ↻
                  </button>
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`Supprimer le document ${doc.titre}`}
                    title="Supprimer"
                    style={{ color: '#dc2626' }}
                    onClick={() => onDelete?.(doc)}
                  >
                    ✕
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
