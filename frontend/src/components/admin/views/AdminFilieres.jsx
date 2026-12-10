import { useEffect, useState } from 'react'
import { api } from '../../../api'
import FiliereCard from '../FiliereCard'
import ConfirmDialog from '../ConfirmDialog'
import PageHeader from '../../shared/PageHeader'
import LoadingState from '../../shared/LoadingState'
import EmptyState from '../../shared/EmptyState'
import '../admin.css'

function slugify(text) {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

const NIVEAUX = ['Administration', 'Prépa', 'Licence', 'Ingénierie', 'Master', 'Doctorat']
const ETABS = ['IIT', 'ISA', '2I2S', 'ISB']

function FiliereFormModal({ open, initial, onClose, onSave, busy, error }) {
  const editing = !!initial
  const [form, setForm] = useState(() => editing
    ? { ...initial }
    : { label: '', slug: '', etablissement: 'IIT', description: '', niveau: 'Ingénierie' })

  useEffect(() => {
    if (!open) return undefined
    const onKey = e => { if (e.key === 'Escape' && !busy) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, busy, onClose])

  function set(field, value) {
    setForm(prev => ({
      ...prev,
      [field]: value,
      ...(field === 'label' && !editing ? { slug: slugify(value) } : {}),
    }))
  }

  if (!open) return null

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="filiere-modal-title">
      <div className="modal filiere-form-modal">
        <div className="modal-header">
          <h3 id="filiere-modal-title">{editing ? 'Modifier la filière' : 'Nouvelle filière'}</h3>
          <button type="button" className="icon-button" onClick={onClose} disabled={busy} aria-label="Fermer">✕</button>
        </div>

        <form
          onSubmit={e => { e.preventDefault(); onSave(form) }}
          noValidate
          className="filiere-form"
        >
          <label className="filiere-form-field">
            <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>Nom de la filière <span style={{ color: '#dc2626' }}>*</span></span>
            <input
              type="text"
              value={form.label}
              onChange={e => set('label', e.target.value)}
              placeholder="Ex. Génie Logiciel & IA"
              required
              disabled={busy}
            />
          </label>

          <label className="filiere-form-field">
            <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>Slug (identifiant URL) <span style={{ color: '#dc2626' }}>*</span></span>
            <input
              type="text"
              value={form.slug}
              onChange={e => set('slug', e.target.value)}
              placeholder="genie-logiciel"
              required
              disabled={busy || editing}
              pattern="[a-z0-9-]+"
              title="Lettres minuscules, chiffres et tirets uniquement"
            />
            {!editing && <small style={{ color: 'var(--muted)', fontSize: '0.75rem' }}>Auto-généré depuis le nom · non modifiable après création</small>}
          </label>

          <div className="filiere-form-row">
            <label className="filiere-form-field">
              <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>Établissement</span>
              <select value={form.etablissement} onChange={e => set('etablissement', e.target.value)} disabled={busy}>
                {ETABS.map(e => <option key={e} value={e}>{e}</option>)}
              </select>
            </label>
            <label className="filiere-form-field">
              <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>Niveau</span>
              <select value={form.niveau} onChange={e => set('niveau', e.target.value)} disabled={busy}>
                {NIVEAUX.map(n => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          </div>

          <label className="filiere-form-field">
            <span style={{ fontSize: '0.8rem', fontWeight: 600 }}>Description</span>
            <textarea
              value={form.description}
              onChange={e => set('description', e.target.value)}
              rows={3}
              placeholder="Courte description pour les administrateurs"
              disabled={busy}
              className="filiere-form-description"
            />
          </label>

          {error && <div className="form-error" role="alert">{error}</div>}

          <div className="modal-footer" style={{ marginTop: 0 }}>
            <button type="button" className="button ghost" onClick={onClose} disabled={busy}>Annuler</button>
            <button type="submit" className="button primary" disabled={busy || !form.label.trim() || !form.slug.trim()}>
              {busy ? 'Enregistrement…' : editing ? 'Enregistrer les modifications' : 'Créer la filière'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function OptionFormModal({
  open,
  filiere,
  options,
  initial,
  initialKind,
  fixedParent,
  onClose,
  onSave,
  busy,
  error,
}) {
  const [form, setForm] = useState(() => initial
    ? {
        label: initial.label,
        slug: initial.slug,
        description: initial.description || '',
        kind: initial.kind || 'option',
        parent_id: initial.parent_id ? String(initial.parent_id) : '',
      }
    : {
        label: '',
        slug: '',
        description: '',
        kind: initialKind || 'option',
        parent_id: fixedParent ? String(fixedParent.id) : '',
      })
  const editing = Boolean(initial)
  const orientations = options.filter(option => option.kind === 'orientation' && !option.parent_id)

  if (!open) return null

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="option-modal-title">
      <div className="modal option-form-modal">
        <div className="modal-header">
          <h3 id="option-modal-title">
            {editing ? 'Modifier le parcours' : form.kind === 'orientation' ? 'Nouvelle orientation' : 'Nouvelle option'}
          </h3>
          <button type="button" className="icon-button" onClick={onClose} disabled={busy} aria-label="Fermer">✕</button>
        </div>
        <form
          className="filiere-form"
          onSubmit={event => {
            event.preventDefault()
            onSave(form)
          }}
        >
          <label className="filiere-form-field">
            <span>Filière</span>
            <input value={filiere?.label || ''} disabled />
          </label>
          {!editing && !fixedParent && (
            <label className="filiere-form-field">
              <span>Type</span>
              <select
                value={form.kind}
                onChange={event => setForm(prev => ({
                  ...prev,
                  kind: event.target.value,
                  parent_id: event.target.value === 'orientation' ? '' : prev.parent_id,
                }))}
                disabled={busy}
              >
                <option value="orientation">Orientation</option>
                <option value="option">Option</option>
              </select>
            </label>
          )}
          {form.kind === 'option' && !fixedParent && (
            <label className="filiere-form-field">
              <span>Orientation parente</span>
              <select
                value={form.parent_id}
                onChange={event => setForm(prev => ({ ...prev, parent_id: event.target.value }))}
                disabled={busy}
              >
                <option value="">Aucune (option directement sous la filière)</option>
                {orientations.map(orientation => (
                  <option key={orientation.id} value={orientation.id}>{orientation.label}</option>
                ))}
              </select>
            </label>
          )}
          <label className="filiere-form-field">
            <span>Nom</span>
            <input
              value={form.label}
              onChange={event => setForm(prev => ({
                ...prev,
                label: event.target.value,
                ...(!editing ? { slug: slugify(event.target.value) } : {}),
              }))}
              required
              disabled={busy}
              placeholder={form.kind === 'orientation' ? 'Ex. GLID' : 'Ex. Intelligence artificielle'}
            />
          </label>
          <label className="filiere-form-field">
            <span>Slug</span>
            <input value={form.slug} disabled />
          </label>
          <label className="filiere-form-field">
            <span>Description</span>
            <textarea
              value={form.description}
              onChange={event => setForm(prev => ({ ...prev, description: event.target.value }))}
              rows={3}
              disabled={busy}
            />
          </label>
          {error && <div className="form-error" role="alert">{error}</div>}
          <div className="modal-footer" style={{ marginTop: 0 }}>
            <button type="button" className="button ghost" onClick={onClose} disabled={busy}>Annuler</button>
            <button type="submit" className="button primary" disabled={busy || !form.label.trim() || !form.slug.trim()}>
              {busy ? 'Enregistrement…' : editing ? 'Enregistrer' : 'Créer'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function AdminFilieres({ addToast }) {
  const [filieres, setFilieres] = useState([])
  const [options, setOptions] = useState({})
  const [loading, setLoading] = useState(true)

  // Modal filière
  const [filiereModal, setFiliereModal] = useState({ open: false, initial: null })
  const [savingFiliere, setSavingFiliere] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [optionModal, setOptionModal] = useState({
    open: false, filiere: null, initial: null, kind: 'option', parent: null,
  })
  const [savingOption, setSavingOption] = useState(false)
  const [optionSaveError, setOptionSaveError] = useState('')

  // Confirm suppression filière
  const [deleteConfirm, setDeleteConfirm] = useState({ open: false, filiere: null })
  const [deleting, setDeleting] = useState(false)

  // Confirm suppression option
  const [optionDeleteConfirm, setOptionDeleteConfirm] = useState({ open: false, slug: null, option: null })

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const data = await api.filieres()
        if (!active) return
        setFilieres(Array.isArray(data) ? data : [])
        const entries = await Promise.all((data || []).map(async f => {
          try { return [f.slug, await api.filiereOptions(f.id)] }
          catch { return [f.slug, []] }
        }))
        if (active) setOptions(Object.fromEntries(entries))
      } catch (err) {
        if (active) {
          setFilieres([])
          setOptions({})
          addToast?.(err.message || 'Impossible de charger les filières.', 'error')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => { active = false }
  }, [addToast])

  // ── Filière CRUD ──
  async function handleSaveFiliere(form) {
    setSavingFiliere(true)
    setSaveError('')
    try {
      const payload = {
        slug: form.slug,
        label: form.label,
        etablissement: form.etablissement,
        description: form.description || '',
        niveau: form.niveau || '',
      }
      if (filiereModal.initial) {
        const updated = await api.updateFiliere(filiereModal.initial.id, payload)
        setFilieres(prev => prev.map(f => f.id === updated.id ? updated : f))
        addToast?.('Filière mise à jour.', 'success')
      } else {
        const created = await api.createFiliere(payload)
        setFilieres(prev => [...prev, created].sort((a, b) => a.label.localeCompare(b.label, 'fr')))
        setOptions(prev => ({ ...prev, [created.slug]: [] }))
        addToast?.('Filière créée.', 'success')
      }
      setFiliereModal({ open: false, initial: null })
    } catch (err) {
      setSaveError(err.message || 'Erreur lors de la sauvegarde.')
    } finally {
      setSavingFiliere(false)
    }
  }

  async function handleDeleteFiliere() {
    if (!deleteConfirm.filiere) return
    setDeleting(true)
    try {
      await api.deleteFiliere(deleteConfirm.filiere.slug)
      setFilieres(prev => prev.filter(f => f.id !== deleteConfirm.filiere.id))
      setOptions(prev => { const next = { ...prev }; delete next[deleteConfirm.filiere.slug]; return next })
      addToast?.('Filière supprimée.', 'success')
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de la suppression.', 'error')
    } finally {
      setDeleting(false)
      setDeleteConfirm({ open: false, filiere: null })
    }
  }

  // ── Orientation and option CRUD ──
  async function handleSaveOption(form) {
    const { filiere, initial } = optionModal
    if (!filiere) return
    setSavingOption(true)
    setOptionSaveError('')
    try {
      const payload = {
        slug: initial?.slug || slugify(form.label),
        label: form.label.trim(),
        description: form.description || '',
        kind: initial?.kind || form.kind,
        parent_id: form.parent_id ? Number(form.parent_id) : null,
      }
      if (initial) {
        const updated = await api.updateOption(initial.id, payload)
        setOptions(prev => ({
          ...prev,
          [filiere.slug]: (prev[filiere.slug] || []).map(option => option.id === updated.id ? updated : option),
        }))
        addToast?.('Orientation ou option modifiée.', 'success')
      } else {
        const created = await api.createOption(filiere.id, payload)
        setOptions(prev => ({ ...prev, [filiere.slug]: [...(prev[filiere.slug] || []), created] }))
        setFilieres(prev => prev.map(item => item.id === filiere.id
          ? { ...item, option_count: (item.option_count || 0) + 1 }
          : item))
        addToast?.(payload.kind === 'orientation' ? 'Orientation ajoutée.' : 'Option ajoutée.', 'success')
      }
      setOptionModal({ open: false, filiere: null, initial: null, kind: 'option', parent: null })
    } catch (err) {
      setOptionSaveError(err.message || 'Erreur lors de la sauvegarde du parcours.')
    } finally {
      setSavingOption(false)
    }
  }

  async function handleDeleteOption() {
    const { slug, option } = optionDeleteConfirm
    try {
      const filiere = filieres.find(item => item.slug === slug)
      if (!filiere || !option) throw new Error('Le parcours sélectionné est introuvable.')
      await api.deleteOption(option.id)
      const refreshed = await api.filiereOptions(filiere.id)
      setOptions(prev => ({ ...prev, [slug]: refreshed }))
      setFilieres(prev => prev.map(f => f.slug === slug ? { ...f, option_count: refreshed.length } : f))
      addToast?.('Orientation ou option supprimée.', 'success')
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de la suppression.', 'error')
    } finally {
      setOptionDeleteConfirm({ open: false, slug: null, option: null })
    }
  }

  if (loading) return <LoadingState label="Chargement des filières…" />

  return (
    <div className="admin-view-enter">
      <PageHeader
        eyebrow="ADMINISTRATION"
        title="Filières, orientations et options"
        description="Gérez les filières, leurs orientations et les options de spécialisation."
        action={
          <button
            type="button"
            className="button primary"
            onClick={() => { setSaveError(''); setFiliereModal({ open: true, initial: null }) }}
            aria-label="Créer une nouvelle filière"
          >
            + Nouvelle filière
          </button>
        }
      />

      {filieres.length === 0 ? (
        <EmptyState
          message="Aucune filière configurée."
          action="Créer la première filière"
          onAction={() => setFiliereModal({ open: true, initial: null })}
        />
      ) : (
        <div className="filieres-grid">
          {filieres.map(filiere => (
            <FiliereCard
              key={filiere.slug}
              filiere={filiere}
              options={options[filiere.slug] || []}
              onEdit={f => { setSaveError(''); setFiliereModal({ open: true, initial: f }) }}
              onDelete={f => setDeleteConfirm({ open: true, filiere: f })}
              onAddOption={(slug, kind, parent) => {
                const filiere = filieres.find(item => item.slug === slug)
                setOptionSaveError('')
                setOptionModal({ open: true, filiere, initial: null, kind, parent: parent || null })
              }}
              onEditOption={(slug, option) => {
                const filiere = filieres.find(item => item.slug === slug)
                setOptionSaveError('')
                setOptionModal({ open: true, filiere, initial: option, kind: option.kind, parent: null })
              }}
              onDeleteOption={(slug, opt) => setOptionDeleteConfirm({ open: true, slug, option: opt })}
            />
          ))}
        </div>
      )}

      {/* Modal filière */}
      {filiereModal.open && (
        <FiliereFormModal
          open={filiereModal.open}
          initial={filiereModal.initial}
          onClose={() => setFiliereModal({ open: false, initial: null })}
          onSave={handleSaveFiliere}
          busy={savingFiliere}
          error={saveError}
        />
      )}

      {optionModal.open && optionModal.filiere && (
        <OptionFormModal
          open={optionModal.open}
          filiere={optionModal.filiere}
          options={options[optionModal.filiere.slug] || []}
          initial={optionModal.initial}
          initialKind={optionModal.kind}
          fixedParent={optionModal.parent}
          onClose={() => setOptionModal({ open: false, filiere: null, initial: null, kind: 'option', parent: null })}
          onSave={handleSaveOption}
          busy={savingOption}
          error={optionSaveError}
        />
      )}

      {/* Confirm suppression filière */}
      <ConfirmDialog
        open={deleteConfirm.open}
        title="Supprimer la filière"
        message={`Supprimer "${deleteConfirm.filiere?.label}" ? Cette action est irréversible et supprimera également les références aux documents RAG associés.`}
        confirmLabel="Supprimer"
        onConfirm={handleDeleteFiliere}
        onCancel={() => setDeleteConfirm({ open: false, filiere: null })}
        danger
        busy={deleting}
      />

      {/* Confirm suppression option */}
      <ConfirmDialog
        open={optionDeleteConfirm.open}
        title="Supprimer le parcours"
        message={`Supprimer "${optionDeleteConfirm.option?.label}" ? Si c'est une orientation, ses options seront également supprimées.`}
        confirmLabel="Supprimer"
        onConfirm={handleDeleteOption}
        onCancel={() => setOptionDeleteConfirm({ open: false, slug: null, option: null })}
        danger
      />
    </div>
  )
}
