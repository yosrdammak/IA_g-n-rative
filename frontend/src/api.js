const API_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

async function request(path, options = {}) {
  const token = localStorage.getItem('smartcampus_token')
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers },
  })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    let detail = 'Données invalides ou requête refusée.'
    if (typeof body.detail === 'string') {
      detail = body.detail
    } else if (Array.isArray(body.detail)) {
      detail = body.detail.map(e => `${e.loc ? e.loc.filter(x => x !== 'body').join('.') + ': ' : ''}${e.msg}`).join(', ')
    } else if (typeof body.message === 'string') {
      detail = body.message
    }
    throw new Error(detail)
  }
  return body
}

export const api = {
  login: (email, password) => request('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (data) => request('/api/auth/register', { method: 'POST', body: JSON.stringify(data) }),
  googleConfig: () => request('/api/auth/google/config'),
  googleLogin: (credential) => request('/api/auth/google', { method: 'POST', body: JSON.stringify({ credential }) }),
  programs: () => request('/api/programs'),
  programCatalogue: () => request('/api/program-catalogue'),

  recommendations: () => request('/api/recommendations'),
  profile: () => request('/api/profile'),
  profileOptions: () => request('/api/profile/options'),
  updateProfile: (data) => request('/api/profile', { method: 'PUT', body: JSON.stringify(data) }),
  applications: () => request('/api/applications'),
  apply: (program_id, phone) => request('/api/applications', { method: 'POST', body: JSON.stringify({ program_id, phone, consent: true }) }),
  conversations: () => request('/api/conversations'),
  chat: (message, conversation_id) => request('/api/chat', { method: 'POST', body: JSON.stringify({ message, conversation_id }) }),
  dashboard: () => request('/api/dashboard'),

  // --- RAG (base de connaissances IIT Sfax) ---
  ragStatus: () => request('/api/rag/status'),
  ragDepartments: () => request('/api/rag/departments'),
  ragDocuments: () => request('/api/rag/documents'),
  ragChat: (message, conversation_id) => request('/api/rag/chat', { method: 'POST', body: JSON.stringify({ message, conversation_id }) }),
  ragChatGuest: (message) => request('/api/rag/chat/guest', { method: 'POST', body: JSON.stringify({ message }) }),
  ragRebuild: () => request('/api/rag/rebuild', { method: 'POST' }),
  // SA-56/SA-58 — Évaluation qualité RAG (questions SA-57 déjà préparées dans rag_eval_questions.json)
  ragEval: () => request('/api/rag/eval', { method: 'POST' }),

  // --- Admin filières ---
  filieres: () => request('/api/admin/filieres'),
  createFiliere: (payload) => request('/api/admin/filieres', { method: 'POST', body: JSON.stringify(payload) }),
  updateFiliere: (filiereId, payload) => request(`/api/admin/filieres/${filiereId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteFiliere: (slug) => request(`/api/admin/filieres/${slug}`, { method: 'DELETE' }),
  filiereOptions: (filiereId) => request(`/api/admin/filieres/${filiereId}/options`),
  createOption: (filiereId, payload) => request(`/api/admin/filieres/${filiereId}/options`, { method: 'POST', body: JSON.stringify(payload) }),
  updateOption: (optionId, payload) => request(`/api/admin/options/${optionId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteOption: (optionId) => request(`/api/admin/options/${optionId}`, { method: 'DELETE' }),
  filiereDocs: (slug) => request(`/api/admin/filieres/${slug}/docs`),
  adminRagDocuments: () => request('/api/admin/rag/documents'),
  adminRagDocument: (documentId) => request(`/api/admin/rag/documents/${documentId}`),
  updateRagDocument: (documentId, payload) => {
    const token = localStorage.getItem('smartcampus_token')
    const formData = new FormData()
    Object.entries(payload).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') {
        formData.append(key, value instanceof File ? value : String(value))
      }
    })
    return fetch(`${API_URL}/api/admin/rag/documents/${documentId}`, {
      method: 'PUT',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    }).then(async response => {
      const body = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(typeof body.detail === 'string' ? body.detail : 'Erreur lors de la modification.')
      }
      return body
    })
  },
  deleteRagDocument: (documentId) => request(`/api/admin/rag/documents/${documentId}`, { method: 'DELETE' }),
  reindexRagDocument: (documentId) => request(`/api/admin/rag/documents/${documentId}/reindex`, { method: 'POST' }),
  adminStats: () => request('/api/admin/stats'),
  createRagDocument: (payload) => {
    const token = localStorage.getItem('smartcampus_token')
    const formData = new FormData()
    Object.entries(payload).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') formData.append(k, v instanceof File ? v : String(v))
    })
    return fetch(`${API_URL}/api/admin/rag/documents`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    }).then(async res => {
      const body = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Erreur lors de la création.')
      return body
    })
  },
  downloadRagDocument: async (documentId, filename) => {
    const token = localStorage.getItem('smartcampus_token')
    const response = await fetch(`${API_URL}/api/admin/rag/documents/${documentId}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      throw new Error(typeof body.detail === 'string' ? body.detail : 'Téléchargement impossible.')
    }
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename || `document-${documentId}.pdf`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  },
  uploadDoc: (slug, file, optionId) => {
    const token = localStorage.getItem('smartcampus_token')
    const formData = new FormData()
    formData.append('file', file)
    if (optionId) formData.append('option_id', String(optionId))
    return fetch(`${API_URL}/api/admin/filieres/${slug}/docs`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    }).then(async res => {
      const body = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(body.detail || 'Erreur lors de l\'upload.')
      return body
    })
  },
  deleteDoc: (slug, filename) => request(`/api/admin/filieres/${slug}/docs/${encodeURIComponent(filename)}`, { method: 'DELETE' }),
  rebuildFiliereIndex: (slug) => request(`/api/admin/filieres/${slug}/rebuild`, { method: 'POST' }),
  adminPrograms: () => request('/api/admin/programs'),
  adminDashboard: () => request('/api/dashboard'),
}

export function saveSession(session) {
  localStorage.setItem('smartcampus_token', session.access_token)
  localStorage.setItem('smartcampus_user', JSON.stringify(session.user))
}
export function clearSession() { localStorage.removeItem('smartcampus_token'); localStorage.removeItem('smartcampus_user') }
export function storedUser() { try { return JSON.parse(localStorage.getItem('smartcampus_user')) } catch { return null } }
