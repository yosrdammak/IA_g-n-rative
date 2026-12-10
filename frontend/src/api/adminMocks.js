// src/api/adminMocks.js
export const mockFilieres = [
  {
    slug: 'genie-logiciel',
    label: 'Génie Logiciel & IA',
    etablissement: 'IIT',
    description: 'Ingénierie logicielle, IA, data.',
    niveau: 'Ingénierie',
    doc_count: 3,
    option_count: 2,
  },
  {
    slug: 'cycle-prepa',
    label: 'Cycle Préparatoire',
    etablissement: 'IIT',
    description: 'Maths, physique, prépa ingénieur.',
    niveau: 'Prépa',
    doc_count: 2,
    option_count: 1,
  },
  {
    slug: 'management',
    label: 'Management & Finance',
    etablissement: 'ISB',
    description: 'Gestion, commerce, entrepreneuriat.',
    niveau: 'Licence',
    doc_count: 4,
    option_count: 3,
  },
]

export const mockOptions = {
  'genie-logiciel': [
    { id: 'gl-ia', label: 'Intelligence Artificielle', description: 'ML, deep learning, NLP.' },
    { id: 'gl-web', label: 'Développement Web & Mobile', description: 'React, Node, Flutter.' },
  ],
  'cycle-prepa': [
    { id: 'cp-math', label: 'Option Mathématiques', description: 'Maths approfondies.' },
  ],
  management: [
    { id: 'mg-fin', label: 'Finance', description: 'Analyse financière, banque.' },
    { id: 'mg-mkt', label: 'Marketing Digital', description: 'SEO, campagnes, analytics.' },
    { id: 'mg-rh', label: 'Ressources Humaines', description: 'GRH, recrutement.' },
  ],
}

export const mockDocuments = [
  {
    id: 'IIT-001',
    titre: 'Frais de scolarité 2025-2026',
    categorie: 'Tarifs',
    filiere: 'genie-logiciel',
    option: 'gl-ia',
    date_ajout: '2025-01-10',
    statut: 'indexé',
    extrait: 'Les frais annuels pour le cycle ingénieur sont de 6200 DT...',
    source_url: 'https://iit.tn/frais',
  },
  {
    id: 'IIT-002',
    titre: "Conditions d'admission IIT",
    categorie: 'Admission',
    filiere: 'genie-logiciel',
    option: null,
    date_ajout: '2025-01-12',
    statut: 'indexé',
    extrait: 'Pour intégrer IIT, le candidat doit avoir obtenu le bac...',
    source_url: 'https://iit.tn/admission',
  },
  {
    id: 'IIT-003',
    titre: 'Débouchés Génie Logiciel',
    categorie: 'Débouchés',
    filiere: 'genie-logiciel',
    option: 'gl-web',
    date_ajout: '2025-02-01',
    statut: 'en cours',
    extrait: 'Les diplômés accèdent à des postes de développeur...',
    source_url: '',
  },
  {
    id: 'ISB-001',
    titre: 'Présentation ISB Sfax',
    categorie: 'Présentation',
    filiere: 'management',
    option: null,
    date_ajout: '2025-01-08',
    statut: 'indexé',
    extrait: "L'ISB est une école de commerce reconnue...",
    source_url: 'https://isb.tn/presentation',
  },
  {
    id: 'ISB-002',
    titre: 'Programme Finance ISB',
    categorie: 'Programme',
    filiere: 'management',
    option: 'mg-fin',
    date_ajout: '2025-01-15',
    statut: 'erreur',
    extrait: 'La licence finance couvre les marchés financiers...',
    source_url: '',
  },
]

export const mockRagStatus = {
  available: true,
  embed_model: 'bge-m3',
  llm_model: 'llama3.2:3b',
  ollama_url: 'http://localhost:11434',
  chunks_count: 47,
  last_rebuild: '2025-02-01T10:30:00Z',
}
