import { useEffect, useRef, useState } from 'react'
import { api } from '../../api'
import './admin.css'

const CATEGORIES = ['Admission', 'Tarifs', 'Programme', 'Débouchés', 'Présentation', 'Règlement', 'Autre']
const ACCEPTED_TYPES = ['.pdf', '.docx', '.txt']
const MAX_SIZE_MB = 50

function FormField({ label, required, children, hint }) {
  return (
    <label className="rag-form-field">
      <span>
        {label}{required && <span style={{ color: '#dc2626' }}> *</span>}
      </span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  )
}

export default function DocumentUploadModal({ open, filieres = [], optionsBySlug = {}, onClose, onSuccess }) {
  const [tab, setTab] = useState('file') // 'file' | 'text'
  const [form, setForm] = useState({
    titre: '',
    categorie: '',
    filiere: '',
    option: '',
    source_url: '',
    contenu: '',
  })
  const [file, setFile] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const [progress, setProgress] = useState(0)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const fileInputRef = useRef(null)

  // Reset on open
  useEffect(() => {
    if (open) {
      setTab('file')
      setForm({ titre: '', categorie: '', filiere: '', option: '', source_url: '', contenu: '' })
      setFile(null)
      setDragOver(false)
      setProgress(0)
      setUploading(false)
      setError('')
    }
  }, [open])

  // Escape closes
  useEffect(() => {
    if (!open) return undefined
    const onKey = e => { if (e.key === 'Escape' && !uploading) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, uploading, onClose])

  const availableOptions = form.filiere ? (optionsBySlug[form.filiere] || []) : []

  function set(field, value) {
    setForm(prev => ({
      ...prev,
      [field]: value,
      // Reset option when filiere changes
      ...(field === 'filiere' ? { option: '' } : {}),
    }))
  }

  function validateFile(f) {
    if (!f) return 'Aucun fichier sélectionné.'
    const ext = f.name.split('.').pop().toLowerCase()
    if (!['pdf', 'docx', 'txt'].includes(ext)) return `Format non supporté (.${ext}). Formats acceptés : PDF, DOCX, TXT.`
    if (f.size > MAX_SIZE_MB * 1024 * 1024) return `Fichier trop lourd (max ${MAX_SIZE_MB} MB).`
    return null
  }

  function handleDrop(e) {
    e.preventDefault()
    setDragOver(false)
    const dropped = e.dataTransfer.files[0]
    if (dropped) {
      const err = validateFile(dropped)
      if (err) { setError(err); return }
      setFile(dropped)
      setError('')
      if (!form.titre) set('titre', dropped.name.replace(/\.[^.]+$/, ''))
    }
  }

  function handleFileInput(e) {
    const chosen = e.target.files[0]
    if (!chosen) return
    const err = validateFile(chosen)
    if (err) { setError(err); return }
    setFile(chosen)
    setError('')
    if (!form.titre) set('titre', chosen.name.replace(/\.[^.]+$/, ''))
  }

  function validateForm() {
    if (!form.titre.trim()) return 'Le titre est requis.'
    if (!form.categorie) return 'La catégorie est requise.'
    if (!form.filiere) return 'La filière est requise.'
    if (tab === 'file' && !file) return 'Veuillez sélectionner un fichier.'
    if (tab === 'text' && !form.contenu.trim()) return 'Le contenu est requis.'
    return null
  }

  async function handleSubmit(e) {
    e.preventDefault()
    const validationError = validateForm()
    if (validationError) { setError(validationError); return }

    setError('')
    setUploading(true)
    setProgress(10)

    try {
      const filiere = filieres.find(item => item.slug === form.filiere)
      if (!filiere) throw new Error('La filière sélectionnée est introuvable.')
      setProgress(25)
      const result = await api.createRagDocument({
        titre: form.titre.trim(),
        categorie: form.categorie,
        source_url: form.source_url,
        filiere_id: filiere.id,
        option_id: form.option || undefined,
        ...(tab === 'file' ? { file } : { contenu: form.contenu.trim() }),
      })
      setProgress(100)
      onSuccess?.(result)
      onClose()
    } catch (err) {
      setError(err.message || "Erreur lors de l'envoi du document.")
      setProgress(0)
    } finally {
      setUploading(false)
    }
  }

  if (!open) return null

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="upload-modal-title">
      <div className="modal rag-document-modal">
        {/* Header */}
        <div className="modal-header">
          <h3 id="upload-modal-title">Ajouter un document RAG</h3>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            disabled={uploading}
            aria-label="Fermer le formulaire d'ajout"
          >
            ✕
          </button>
        </div>

        {/* Tabs */}
        <div className="modal-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'file'}
            className={`modal-tab${tab === 'file' ? ' active' : ''}`}
            onClick={() => setTab('file')}
          >
            📄 Uploader un fichier
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'text'}
            className={`modal-tab${tab === 'text' ? ' active' : ''}`}
            onClick={() => setTab('text')}
          >
            ✍ Texte libre
          </button>
        </div>

        <form className="rag-document-form" onSubmit={handleSubmit} noValidate>
          <div className="modal-form-grid">
            {/* Titre */}
            <div className="full-width">
              <FormField label="Titre du document" required>
                <input
                  type="text"
                  value={form.titre}
                  onChange={e => set('titre', e.target.value)}
                  placeholder="Ex. Frais de scolarité 2026-2027"
                  required
                  disabled={uploading}
                />
              </FormField>
            </div>

            {/* Catégorie */}
            <FormField label="Catégorie" required>
              <select value={form.categorie} onChange={e => set('categorie', e.target.value)} required disabled={uploading}>
                <option value="">— Choisir —</option>
                {CATEGORIES.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            </FormField>

            {/* Source URL */}
            <FormField label="URL source" hint="Optionnel · lien vers la page officielle">
              <input
                type="url"
                value={form.source_url}
                onChange={e => set('source_url', e.target.value)}
                placeholder="https://iit.tn/..."
                disabled={uploading}
              />
            </FormField>

            {/* Filière */}
            <FormField label="Filière" required>
              <select value={form.filiere} onChange={e => set('filiere', e.target.value)} required disabled={uploading}>
                <option value="">— Choisir —</option>
                {filieres.map(f => (
                  <option key={f.slug} value={f.slug}>{f.label}</option>
                ))}
              </select>
            </FormField>

            {/* Parcours (dépend de la filière) */}
            <FormField label="Orientation ou option" hint="Optionnel · laisser vide si le document concerne toute la filière">
              <select
                value={form.option}
                onChange={e => set('option', e.target.value)}
                disabled={uploading || availableOptions.length === 0}
              >
                <option value="">— Toutes les options —</option>
                {availableOptions.map(option => {
                  const parent = availableOptions.find(item => item.id === option.parent_id)
                  return (
                    <option key={option.id} value={option.id}>
                      {parent ? `${parent.label} — ${option.label}` : option.label}
                    </option>
                  )
                })}
              </select>
            </FormField>
          </div>

          {/* Zone spécifique à l'onglet */}
          <div className="rag-tab-content">
            {tab === 'file' ? (
              <>
                {/* Drop Zone */}
                <div
                  className={`upload-zone${dragOver ? ' drag-over' : ''}`}
                  onDragOver={e => { e.preventDefault(); setDragOver(true) }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  role="button"
                  tabIndex={0}
                  aria-label="Zone de dépôt de fichier. Cliquez ou glissez un fichier ici."
                  onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') fileInputRef.current?.click() }}
                >
                  <div className="upload-zone-icon">📂</div>
                  <div className="upload-zone-title">
                    {file ? file.name : 'Glissez un fichier ou cliquez pour parcourir'}
                  </div>
                  <div className="upload-zone-hint">PDF, DOCX, TXT · max {MAX_SIZE_MB} MB</div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept={ACCEPTED_TYPES.join(',')}
                    onChange={handleFileInput}
                    style={{ display: 'none' }}
                    aria-hidden="true"
                  />
                </div>
                {file && (
                  <div className="upload-file-info">
                    <span>📄</span>
                    <span>{file.name}</span>
                    <span style={{ color: 'var(--muted)', fontSize: '0.75rem', marginLeft: 'auto' }}>
                      {(file.size / 1024 / 1024).toFixed(2)} MB
                    </span>
                    <button
                      type="button"
                      className="icon-button"
                      aria-label="Retirer le fichier sélectionné"
                      onClick={() => setFile(null)}
                    >
                      ✕
                    </button>
                  </div>
                )}
              </>
            ) : (
              <FormField label="Contenu du document" required>
                <textarea
                  value={form.contenu}
                  onChange={e => set('contenu', e.target.value)}
                  placeholder="Collez ou saisissez le contenu du document ici…"
                  rows={8}
                  required
                  disabled={uploading}
                  className="rag-form-textarea"
                />
              </FormField>
            )}
          </div>

          {/* Progress bar */}
          {uploading && (
            <div className="upload-progress" style={{ marginTop: '1rem' }}>
              <div className="upload-progress-bar" style={{ width: `${progress}%` }} role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Progression de l'upload" />
            </div>
          )}

          {/* Error */}
          {error && (
            <div className="form-error" role="alert" style={{ marginTop: '0.75rem' }}>{error}</div>
          )}

          {/* Footer */}
          <div className="modal-footer">
            <button type="button" className="button ghost" onClick={onClose} disabled={uploading}>
              Annuler
            </button>
            <button type="submit" className="button primary" disabled={uploading}>
              {uploading ? `Enregistrement… ${progress}%` : 'Ajouter le document'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
