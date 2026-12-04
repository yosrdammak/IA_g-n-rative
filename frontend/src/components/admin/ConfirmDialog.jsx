import { useEffect } from 'react'
import './admin.css'

export default function ConfirmDialog({ open, title, message, confirmLabel = 'Confirmer', onConfirm, onCancel, danger = false, busy = false }) {
  useEffect(() => {
    if (!open) return undefined
    function onKey(e) {
      if (e.key === 'Escape') onCancel?.()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel])

  if (!open) return null

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
      <div className="modal confirm-dialog">
        <div className="modal-header">
          <h3 id="confirm-title">{title || 'Confirmer'}</h3>
          <button type="button" onClick={onCancel} aria-label="Fermer la fenêtre de confirmation" className="icon-button">✕</button>
        </div>
        <p style={{ color: 'var(--muted)', fontSize: '0.9rem', margin: 0, lineHeight: 1.6 }}>{message}</p>
        <div className="modal-footer">
          <button type="button" className="button ghost" onClick={onCancel} disabled={busy}>Annuler</button>
          <button type="button" className={`button ${danger ? 'danger' : 'primary'}`} onClick={onConfirm} disabled={busy}>
            {busy ? 'En cours…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
