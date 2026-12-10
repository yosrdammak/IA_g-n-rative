import { useEffect, useRef, useState } from 'react'
import { api } from '../../../api'
import DocumentTable from '../DocumentTable'
import DocumentUploadModal from '../DocumentUploadModal'
import ConfirmDialog from '../ConfirmDialog'
import PageHeader from '../../shared/PageHeader'
import '../admin.css'

function DocPreviewModal({ open, doc, onClose }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = e => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open || !doc) return null

  return (
    <div className="modal-overlay doc-preview-modal" role="dialog" aria-modal="true" aria-labelledby="doc-preview-title">
      <div className="modal" style={{ maxWidth: '600px' }}>
        <div className="modal-header">
          <h3 id="doc-preview-title">{doc.titre}</h3>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Fermer la prévisualisation">✕</button>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div className="doc-preview-field">
            <label>Identifiant</label>
            <p style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>{doc.id}</p>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
            <div className="doc-preview-field">
              <label>Catégorie</label>
              <p>{doc.categorie || '—'}</p>
            </div>
            <div className="doc-preview-field">
              <label>Statut</label>
              <span className={`status-badge status-${doc.statut === 'indexé' ? 'success' : doc.statut === 'en cours' ? 'warning' : 'danger'}`}>
                {doc.statut}
              </span>
            </div>
            <div className="doc-preview-field">
              <label>Filière</label>
              <p>{doc.filiere || '—'}</p>
            </div>
            <div className="doc-preview-field">
              <label>Option</label>
              <p>{doc.option || '—'}</p>
            </div>
          </div>
          <div className="doc-preview-field">
            <label>Date d'ajout</label>
            <p>{doc.date_ajout ? new Date(doc.date_ajout).toLocaleDateString('fr-FR') : '—'}</p>
          </div>
          {doc.extrait && (
            <div className="doc-preview-field">
              <label>Extrait</label>
              <p style={{ lineHeight: '1.6' }}>{doc.extrait}</p>
            </div>
          )}
          {doc.source_url && (
            <div className="doc-preview-field">
              <label>Source</label>
              <a
                href={doc.source_url}
                target="_blank"
                rel="noopener noreferrer"
                style={{ color: 'var(--purple)', fontSize: '0.875rem', wordBreak: 'break-all' }}
              >
                {doc.source_url}
              </a>
            </div>
          )}
        </div>

        <div className="modal-footer">
          <button type="button" className="button ghost" onClick={onClose}>Fermer</button>
        </div>
      </div>
    </div>
  )
}

function DocumentEditModal({ document, filieres, optionsBySlug, onClose, onSave, busy, error }) {
  const fileInputRef = useRef(null)
  const [replacementFile, setReplacementFile] = useState(null)
  const [fileError, setFileError] = useState('')
  const [form, setForm] = useState(() => ({
    titre: document?.titre || '',
    categorie: document?.categorie || '',
    source_url: document?.source_url || '',
    filiere_id: document?.filiere_id ? String(document.filiere_id) : '',
    option_id: document?.option_id ? String(document.option_id) : '',
  }))

  if (!document) return null

  const selectedFiliere = filieres.find(filiere => String(filiere.id) === form.filiere_id)
  const options = optionsBySlug[selectedFiliere?.slug] || []

  function chooseFile(file) {
    if (!file) return
    const extension = file.name.split('.').pop()?.toLowerCase()
    if (!['pdf', 'docx', 'txt'].includes(extension)) {
      setFileError('Formats acceptés : PDF, DOCX, TXT.')
      return
    }
    if (file.size > 50 * 1024 * 1024) {
      setFileError('Fichier trop volumineux (50 MB max).')
      return
    }
    setReplacementFile(file)
    setFileError('')
  }

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="edit-document-title">
      <div className="modal rag-document-modal">
        <div className="modal-header">
          <h3 id="edit-document-title">Modifier le document</h3>
          <button type="button" className="icon-button" onClick={onClose} disabled={busy} aria-label="Fermer">✕</button>
        </div>
        <form
          className="rag-document-form"
          onSubmit={event => {
            event.preventDefault()
            onSave({
              titre: form.titre.trim(),
              categorie: form.categorie,
              source_url: form.source_url.trim(),
              filiere_id: form.filiere_id ? Number(form.filiere_id) : null,
              option_id: form.option_id ? Number(form.option_id) : null,
              file: replacementFile || undefined,
            })
          }}
        >
          <label className="rag-form-field">
            <span>Titre du document</span>
            <input
              value={form.titre}
              onChange={event => setForm(prev => ({ ...prev, titre: event.target.value }))}
              required
              maxLength={300}
              disabled={busy}
            />
          </label>
          <div className="rag-form-row">
            <label className="rag-form-field">
              <span>Catégorie</span>
              <input
                value={form.categorie}
                onChange={event => setForm(prev => ({ ...prev, categorie: event.target.value }))}
                maxLength={80}
                disabled={busy}
              />
            </label>
            <label className="rag-form-field">
              <span>Filière</span>
              <select
                value={form.filiere_id}
                onChange={event => setForm(prev => ({ ...prev, filiere_id: event.target.value, option_id: '' }))}
                disabled={busy}
              >
                <option value="">Aucune filière</option>
                {filieres.map(filiere => (
                  <option key={filiere.id} value={filiere.id}>{filiere.label}</option>
                ))}
              </select>
            </label>
          </div>
          <label className="rag-form-field">
            <span>Orientation ou option</span>
            <select
              value={form.option_id}
              onChange={event => setForm(prev => ({ ...prev, option_id: event.target.value }))}
              disabled={busy || options.length === 0}
            >
              <option value="">Aucun parcours précis</option>
              {options.map(option => {
                const parent = options.find(item => item.id === option.parent_id)
                return (
                  <option key={option.id} value={option.id}>
                    {parent ? `${parent.label} — ${option.label}` : option.label}
                  </option>
                )
              })}
            </select>
          </label>
          <label className="rag-form-field">
            <span>URL source</span>
            <input
              type="url"
              value={form.source_url}
              onChange={event => setForm(prev => ({ ...prev, source_url: event.target.value }))}
              maxLength={500}
              disabled={busy}
            />
          </label>
          {document.doc_type === 'fichier' && (
            <div className="rag-form-field">
              <span>Fichier du document</span>
              <div
                className="upload-zone"
                onDragOver={event => { event.preventDefault(); event.dataTransfer.dropEffect = 'copy' }}
                onDrop={event => {
                  event.preventDefault()
                  chooseFile(event.dataTransfer.files[0])
                }}
                onClick={() => fileInputRef.current?.click()}
                role="button"
                tabIndex={0}
                aria-label="Choisir le fichier de remplacement"
                onKeyDown={event => {
                  if (event.key === 'Enter' || event.key === ' ') fileInputRef.current?.click()
                }}
              >
                <div className="upload-zone-icon">📂</div>
                <div className="upload-zone-title">
                  {replacementFile?.name || 'Choisir un nouveau fichier'}
                </div>
                <div className="upload-zone-hint">
                  {replacementFile
                    ? `${(replacementFile.size / 1024 / 1024).toFixed(2)} MB`
                    : `Fichier actuel : ${document.extrait || document.titre}. Cliquer pour le remplacer.`}
                </div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={event => chooseFile(event.target.files[0])}
                  disabled={busy}
                  style={{ display: 'none' }}
                  aria-hidden="true"
                />
              </div>
              <small>Laisser vide pour conserver le fichier actuel. PDF, DOCX, TXT · max 50 MB.</small>
              {replacementFile && (
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => {
                    setReplacementFile(null)
                    if (fileInputRef.current) fileInputRef.current.value = ''
                  }}
                  disabled={busy}
                >
                  Retirer le nouveau fichier
                </button>
              )}
              {fileError && <div className="form-error" role="alert">{fileError}</div>}
            </div>
          )}
          {error && <div className="form-error" role="alert">{error}</div>}
          <div className="modal-footer">
            <button type="button" className="button ghost" onClick={onClose} disabled={busy}>Annuler</button>
            <button type="submit" className="button primary" disabled={busy || !form.titre.trim() || Boolean(fileError)}>
              {busy ? 'Enregistrement…' : 'Enregistrer les modifications'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function AdminDocuments({ addToast }) {
  const [documents, setDocuments] = useState([])
  const [filieres, setFilieres] = useState([])
  const [optionsBySlug, setOptionsBySlug] = useState({})
  const [loading, setLoading] = useState(true)

  // Filters
  const [filterFiliere, setFilterFiliere] = useState('')
  const [filterOption, setFilterOption] = useState('')
  const [filterCategorie, setFilterCategorie] = useState('')
  const [search, setSearch] = useState('')

  // Modals
  const [uploadOpen, setUploadOpen] = useState(false)
  const [previewDoc, setPreviewDoc] = useState(null)
  const [editDoc, setEditDoc] = useState(null)
  const [editError, setEditError] = useState('')
  const [savingEdit, setSavingEdit] = useState(false)
  const [deleteConfirm, setDeleteConfirm] = useState({ open: false, doc: null })
  const [deleting, setDeleting] = useState(false)
  const [rebuildConfirm, setRebuildConfirm] = useState(false)
  const [rebuilding, setRebuilding] = useState(false)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const [docs, fils] = await Promise.all([api.adminRagDocuments(), api.filieres()])
        if (!active) return
        setDocuments(Array.isArray(docs) ? docs : [])
        setFilieres(Array.isArray(fils) ? fils : [])
        const entries = await Promise.all((fils || []).map(async f => {
          try { return [f.slug, await api.filiereOptions(f.id)] }
          catch { return [f.slug, []] }
        }))
        if (active) setOptionsBySlug(Object.fromEntries(entries))
      } catch (err) {
        if (active) addToast?.(err.message || 'Impossible de charger les documents.', 'error')
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => { active = false }
  }, [addToast])

  const availableOptions = filterFiliere ? (optionsBySlug[filterFiliere] || []) : []

  // Filtered docs
  const filteredDocs = documents.filter(doc => {
    if (filterFiliere && doc.filiere !== filterFiliere) return false
    if (filterOption && doc.option !== filterOption) return false
    if (filterCategorie && doc.categorie !== filterCategorie) return false
    if (search) {
      const q = search.toLowerCase()
      return (
        doc.titre?.toLowerCase().includes(q) ||
        doc.extrait?.toLowerCase().includes(q) ||
        doc.categorie?.toLowerCase().includes(q)
      )
    }
    return true
  })

  const categories = [...new Set(documents.map(d => d.categorie).filter(Boolean))]

  async function handleUploadSuccess() {
    try {
      const docs = await api.adminRagDocuments()
      setDocuments(Array.isArray(docs) ? docs : [])
      addToast?.('Document ajouté avec succès.', 'success')
    } catch (err) {
      addToast?.(err.message || 'Le document est ajouté, mais la liste n’a pas pu être actualisée.', 'error')
    }
  }

  async function handleDownload(doc) {
    try {
      await api.downloadRagDocument(doc.id, doc.extrait || `${doc.titre}.pdf`)
    } catch (err) {
      addToast?.(err.message || 'Téléchargement impossible.', 'error')
    }
  }

  async function handleDelete() {
    if (!deleteConfirm.doc) return
    setDeleting(true)
    try {
      await api.deleteRagDocument(deleteConfirm.doc.id)
      setDocuments(prev => prev.filter(d => d.id !== deleteConfirm.doc.id))
      addToast?.('Document supprimé.', 'success')
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de la suppression.', 'error')
    } finally {
      setDeleting(false)
      setDeleteConfirm({ open: false, doc: null })
    }
  }

  async function handleEditSave(payload) {
    if (!editDoc) return
    setSavingEdit(true)
    setEditError('')
    try {
      const updated = await api.updateRagDocument(editDoc.id, payload)
      setDocuments(prev => prev.map(document => document.id === updated.id ? updated : document))
      setEditDoc(null)
      addToast?.('Document mis à jour.', 'success')
    } catch (err) {
      setEditError(err.message || 'Erreur lors de la modification du document.')
    } finally {
      setSavingEdit(false)
    }
  }

  async function handleReindex(doc) {
    try {
      const result = await api.reindexRagDocument(doc.id)
      setDocuments(prev => prev.map(d => d.id === doc.id ? { ...d, statut: result.statut || d.statut } : d))
      addToast?.(result.message || `Réindexation de "${doc.titre}" terminée.`, result.statut === 'erreur' ? 'error' : 'success')
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de la réindexation.', 'error')
    }
  }

  async function handleRebuildAll() {
    setRebuilding(true)
    try {
      const result = await api.ragRebuild()
      if (result?.success === false) throw new Error(result.error || 'La réindexation a échoué.')
      addToast?.('Index RAG reconstruit avec succès.', 'success')
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de la reconstruction de l’index.', 'error')
    } finally {
      setRebuilding(false)
      setRebuildConfirm(false)
    }
  }

  return (
    <div className="admin-view-enter">
      <PageHeader
        eyebrow="BASE DE CONNAISSANCES"
        title="Document"
        description="Gérez les documents indexés utilisés par l'assistant IA pour répondre aux candidats."
        action={(
          <div className="document-page-actions">
            <button
              type="button"
              className="button ghost"
              onClick={() => setRebuildConfirm(true)}
              disabled={rebuilding}
            >
              {rebuilding ? 'Réindexation…' : 'Réindexer tout'}
            </button>
          <button
            type="button"
            className="button primary"
            onClick={() => setUploadOpen(true)}
            aria-label="Ajouter un nouveau document RAG"
          >
            + Ajouter un document
          </button>
          </div>
        )}
      />

      {/* Toolbar */}
      <div className="docs-toolbar">
        <input
          type="search"
          className="docs-search"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Rechercher un document…"
          aria-label="Rechercher parmi les documents"
        />

        <select
          className="docs-select"
          value={filterFiliere}
          onChange={e => { setFilterFiliere(e.target.value); setFilterOption('') }}
          aria-label="Filtrer par filière"
        >
          <option value="">Toutes les filières</option>
          {filieres.map(f => <option key={f.slug} value={f.slug}>{f.label}</option>)}
        </select>

        {filterFiliere && availableOptions.length > 0 && (
          <select
            className="docs-select"
            value={filterOption}
            onChange={e => setFilterOption(e.target.value)}
            aria-label="Filtrer par option"
          >
            <option value="">Toutes les options</option>
            {availableOptions.map(o => <option key={o.id} value={o.slug}>{o.label}</option>)}
          </select>
        )}

        <select
          className="docs-select"
          value={filterCategorie}
          onChange={e => setFilterCategorie(e.target.value)}
          aria-label="Filtrer par catégorie"
        >
          <option value="">Toutes les catégories</option>
          {categories.map(c => <option key={c} value={c}>{c}</option>)}
        </select>

        {(search || filterFiliere || filterOption || filterCategorie) && (
          <button
            type="button"
            className="button ghost"
            onClick={() => { setSearch(''); setFilterFiliere(''); setFilterOption(''); setFilterCategorie('') }}
            aria-label="Réinitialiser les filtres"
          >
            ✕ Réinitialiser
          </button>
        )}

        <span style={{ fontSize: '0.8rem', color: 'var(--muted)', marginLeft: 'auto' }}>
          {filteredDocs.length} document{filteredDocs.length !== 1 ? 's' : ''}
        </span>
      </div>

      {/* Table */}
      <DocumentTable
        documents={filteredDocs}
        loading={loading}
        onView={setPreviewDoc}
        onEdit={doc => { setEditError(''); setEditDoc(doc) }}
        onAdd={() => setUploadOpen(true)}
        onDownload={handleDownload}
        onDelete={doc => setDeleteConfirm({ open: true, doc })}
        onReindex={handleReindex}
      />

      {/* Upload Modal */}
      <DocumentUploadModal
        open={uploadOpen}
        filieres={filieres}
        optionsBySlug={optionsBySlug}
        onClose={() => setUploadOpen(false)}
        onSuccess={handleUploadSuccess}
      />

      {/* Prévisualisation */}
      <DocPreviewModal
        open={!!previewDoc}
        doc={previewDoc}
        onClose={() => setPreviewDoc(null)}
      />

      {editDoc && <DocumentEditModal
        document={editDoc}
        filieres={filieres}
        optionsBySlug={optionsBySlug}
        onClose={() => setEditDoc(null)}
        onSave={handleEditSave}
        busy={savingEdit}
        error={editError}
      />}

      {/* Confirm suppression */}
      <ConfirmDialog
        open={deleteConfirm.open}
        title="Supprimer le document"
        message={`Supprimer le document "${deleteConfirm.doc?.titre}" ? Cette action est irréversible et le retirera de l'index RAG.`}
        confirmLabel="Supprimer"
        onConfirm={handleDelete}
        onCancel={() => setDeleteConfirm({ open: false, doc: null })}
        danger
        busy={deleting}
      />

      <ConfirmDialog
        open={rebuildConfirm}
        title="Réindexer tous les documents"
        message="Reconstruire l'index RAG à partir des PDF disponibles ?"
        confirmLabel="Réindexer"
        onConfirm={handleRebuildAll}
        onCancel={() => setRebuildConfirm(false)}
        busy={rebuilding}
      />
    </div>
  )
}
