import { useCallback, useEffect, useState } from 'react'
import './admin.css'

export default function Toast({ toasts, onDismiss }) {
  if (!toasts.length) return null
  return (
    <div className="toast-container" role="status" aria-live="polite">
      {toasts.map(t => (
        <ToastItem key={t.id} toast={t} onDismiss={onDismiss} />
      ))}
    </div>
  )
}

function ToastItem({ toast, onDismiss }) {
  useEffect(() => {
    const timer = setTimeout(() => onDismiss(toast.id), toast.duration || 3500)
    return () => clearTimeout(timer)
  }, [toast.id, toast.duration, onDismiss])

  const icon =
    toast.type === 'success' ? '✓' :
    toast.type === 'error' ? '✕' :
    toast.type === 'warning' ? '⚠' : 'ℹ'

  return (
    <div className={`toast ${toast.type || 'info'}`} role="alert">
      <span aria-hidden="true">{icon}</span>
      <span>{toast.message}</span>
      <button
        onClick={() => onDismiss(toast.id)}
        aria-label="Fermer la notification"
        style={{ marginLeft: 'auto', background: 'none', border: 'none', cursor: 'pointer', opacity: 0.6, fontSize: '1rem', lineHeight: 1 }}
      >
        ✕
      </button>
    </div>
  )
}

// Hook utilitaire
export function useToast() {
  const [toasts, setToasts] = useState([])

  const addToast = useCallback((message, type = 'info') => {
    setToasts(prev => [...prev, { id: Date.now() + Math.random(), message, type }])
  }, [])

  const dismiss = useCallback((id) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  return { toasts, addToast, dismiss }
}
