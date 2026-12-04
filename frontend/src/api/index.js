// src/api/index.js
// Réexporte tout depuis le fichier api.js racine + méthodes admin étendues

export { api, saveSession, clearSession, storedUser } from '../api'

// Ré-exporte les mocks pour usage centralisé
export { mockFilieres, mockOptions, mockDocuments, mockRagStatus } from './adminMocks'
