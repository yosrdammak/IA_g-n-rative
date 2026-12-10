import { useEffect, useState } from 'react'
import { api } from '../../../api'
import '../admin.css'

/**
 * SA-56 / SA-58 — Statut du service RAG + évaluation de qualité.
 * Les 15 questions d'évaluation ont été préparées dans le cadre de SA-57
 * (fichier backend/data/rag_eval_questions.json).
 */
export default function AdminRagStatus({ addToast }) {
  const [status, setStatus] = useState(null)
  const [loadingStatus, setLoadingStatus] = useState(true)

  const [evalResult, setEvalResult]     = useState(null)
  const [evalLoading, setEvalLoading]   = useState(false)
  const [rebuildLoading, setRebuildLoading] = useState(false)

  // Charger le statut au montage
  useEffect(() => {
    api.ragStatus()
      .then(setStatus)
      .catch(() => setStatus({ available: false, error: 'Impossible de contacter le service RAG.' }))
      .finally(() => setLoadingStatus(false))
  }, [])

  // SA-58 — Lancer l'évaluation automatique
  async function runEval() {
    setEvalLoading(true)
    setEvalResult(null)
    try {
      const result = await api.ragEval()
      setEvalResult(result)
      addToast?.(`Évaluation terminée — Score global : ${result.score_global}/100`, 'info')
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de l\'évaluation', 'error')
    } finally {
      setEvalLoading(false)
    }
  }

  // Reconstruire l'index
  async function runRebuild() {
    setRebuildLoading(true)
    try {
      const result = await api.ragRebuild()
      addToast?.(result.message || 'Index reconstruit avec succès', 'success')
      // Recharger le statut
      const s = await api.ragStatus()
      setStatus(s)
    } catch (err) {
      addToast?.(err.message || 'Erreur lors de la reconstruction', 'error')
    } finally {
      setRebuildLoading(false)
    }
  }

  // Couleur selon le score
  function scoreColor(score) {
    if (score >= 75) return '#16a34a'
    if (score >= 50) return '#d97706'
    return '#dc2626'
  }

  function scoreLabel(score) {
    if (score >= 75) return '✅ Bon'
    if (score >= 50) return '⚠️ Acceptable'
    return '❌ Insuffisant'
  }

  return (
    <div className="admin-view-enter">
      <div className="admin-topbar">
        <h2 className="admin-topbar-title">Statut RAG & Évaluation</h2>
        <div className="admin-topbar-actions">
          <button
            className="button ghost"
            onClick={runRebuild}
            disabled={rebuildLoading}
            aria-label="Reconstruire l'index RAG"
          >
            {rebuildLoading ? '⏳ Reconstruction…' : '🔄 Reconstruire l\'index'}
          </button>
          <button
            className="button primary"
            onClick={runEval}
            disabled={evalLoading}
            aria-label="Lancer l'évaluation qualité du RAG"
          >
            {evalLoading ? '⏳ Évaluation en cours…' : '🧪 Lancer l\'évaluation (SA-58)'}
          </button>
        </div>
      </div>

      {/* ── Statut du service ── */}
      <div className="rag-status-grid" style={{ marginBottom: '1.5rem' }}>
        <div className="rag-status-card panel">
          <p className="eyebrow">ÉTAT DU SERVICE</p>
          {loadingStatus ? (
            <div className="loading"><span />Vérification…</div>
          ) : (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', margin: '0.75rem 0' }}>
                <span style={{ fontSize: '2rem' }}>{status?.available ? '✅' : '❌'}</span>
                <div>
                  <strong style={{ fontSize: '1rem', color: status?.available ? '#16a34a' : '#dc2626' }}>
                    {status?.available ? 'Disponible' : 'Indisponible'}
                  </strong>
                  {status?.error && <p style={{ color: '#dc2626', fontSize: '0.8rem', marginTop: '2px' }}>{status.error}</p>}
                </div>
              </div>
              <div style={{ display: 'grid', gap: '0.4rem', fontSize: '0.82rem', color: 'var(--muted)' }}>
                <span>🤖 LLM : <strong style={{ color: 'var(--ink)' }}>{status?.llm_model || '—'}</strong></span>
                <span>🔢 Embeddings : <strong style={{ color: 'var(--ink)' }}>{status?.embed_model || '—'}</strong></span>
                <span>🌐 Ollama : <strong style={{ color: 'var(--ink)' }}>{status?.ollama_url || '—'}</strong></span>
              </div>
            </>
          )}
        </div>

        <div className="rag-status-card panel">
          <p className="eyebrow">BASE DE CONNAISSANCES</p>
          <div style={{ display: 'grid', gap: '0.75rem', marginTop: '0.75rem' }}>
            <div style={{ display: 'flex', justify: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: '0.82rem', color: 'var(--muted)' }}>Chunks indexés</span>
              <strong style={{ fontSize: '1.4rem', color: 'var(--purple)' }}>{status?.chunks ?? '—'}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: '0.82rem', color: 'var(--muted)' }}>Documents</span>
              <strong style={{ fontSize: '1.4rem', color: 'var(--purple)' }}>{status?.documents ?? '—'}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: '0.82rem', color: 'var(--muted)' }}>Départements</span>
              <strong style={{ fontSize: '1.4rem', color: 'var(--purple)' }}>{status?.departments ?? '—'}</strong>
            </div>
          </div>
        </div>

        {/* SA-57 — Rappel que les questions sont déjà préparées */}
        <div className="rag-status-card panel" style={{ gridColumn: 'span 2' }}>
          <p className="eyebrow">SA-57 — QUESTIONS D'ÉVALUATION</p>
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginTop: '0.75rem', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '2rem' }}>✅</span>
            <div>
              <strong>15 questions préparées dans <code>rag_eval_questions.json</code></strong>
              <p style={{ color: 'var(--muted)', fontSize: '0.82rem', marginTop: '2px' }}>
                6 catégories : Admission (3) · Frais (3) · Programme (3) · Vie étudiante (2) · Débouchés (2) · Arabizi/Dialecte (2)
              </p>
            </div>
            {!evalResult && (
              <button className="button primary" onClick={runEval} disabled={evalLoading} style={{ marginLeft: 'auto' }}>
                {evalLoading ? '⏳ En cours…' : '🧪 Lancer le test maintenant'}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* ── Résultats d'évaluation (SA-56 / SA-58) ── */}
      {evalLoading && (
        <div className="rag-test-zone panel" role="status" aria-live="polite">
          <div className="loading"><span />Évaluation en cours sur 15 questions… (peut prendre 2-5 min)</div>
        </div>
      )}

      {evalResult && !evalLoading && (
        <div className="rag-test-zone panel">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.25rem', flexWrap: 'wrap', gap: '1rem' }}>
            <div>
              <p className="eyebrow">SA-56/SA-58 — RÉSULTATS DE L'ÉVALUATION</p>
              <h3 style={{ margin: '4px 0 0', fontSize: '1.1rem' }}>
                Rapport qualité · {evalResult.total_questions} questions testées
              </h3>
              <p style={{ fontSize: '0.78rem', color: 'var(--muted)', marginTop: '2px' }}>
                Source questions : {evalResult.source_questions}
              </p>
            </div>

            {/* Score global */}
            <div style={{ textAlign: 'center' }}>
              <div style={{
                width: 80, height: 80, borderRadius: '50%',
                border: `6px solid ${scoreColor(evalResult.score_global)}`,
                display: 'flex', flexDirection: 'column',
                alignItems: 'center', justifyContent: 'center',
              }}>
                <strong style={{ fontSize: '1.4rem', color: scoreColor(evalResult.score_global), lineHeight: 1 }}>
                  {evalResult.score_global}
                </strong>
                <span style={{ fontSize: '0.65rem', color: 'var(--muted)' }}>/100</span>
              </div>
              <p style={{ fontSize: '0.75rem', marginTop: '4px', fontWeight: 700, color: scoreColor(evalResult.score_global) }}>
                {scoreLabel(evalResult.score_global)}
              </p>
            </div>
          </div>

          {/* Scores par catégorie */}
          <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', marginBottom: '1.25rem' }}>
            {Object.entries(evalResult.scores_par_categorie).map(([cat, score]) => (
              <div key={cat} style={{
                background: 'var(--soft)', borderRadius: '8px', padding: '8px 14px',
                display: 'flex', flexDirection: 'column', alignItems: 'center', minWidth: 90,
              }}>
                <strong style={{ fontSize: '1.1rem', color: scoreColor(score) }}>{score}</strong>
                <span style={{ fontSize: '0.72rem', color: 'var(--muted)', textAlign: 'center' }}>{cat}</span>
              </div>
            ))}
          </div>

          {/* Recommandations */}
          {evalResult.recommandations?.length > 0 && (
            <div style={{ marginBottom: '1.25rem', display: 'grid', gap: '0.5rem' }}>
              <p className="eyebrow">RECOMMANDATIONS</p>
              {evalResult.recommandations.map((r, i) => (
                <div key={i} style={{
                  padding: '10px 14px', borderRadius: '8px',
                  background: r.startsWith('✅') ? '#f0fdf4' : r.startsWith('❌') ? '#fef2f2' : '#fff7ed',
                  fontSize: '0.85rem',
                  color: r.startsWith('✅') ? '#166534' : r.startsWith('❌') ? '#991b1b' : '#92400e',
                }}>
                  {r}
                </div>
              ))}
            </div>
          )}

          {/* Tableau détaillé des questions */}
          <p className="eyebrow" style={{ marginBottom: '0.75rem' }}>DÉTAIL PAR QUESTION</p>
          <div style={{ overflowX: 'auto' }}>
            <table className="docs-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Catégorie</th>
                  <th>Question</th>
                  <th>Score</th>
                  <th>Mots-clés trouvés</th>
                  <th>Mots-clés manquants</th>
                  <th>Sources</th>
                </tr>
              </thead>
              <tbody>
                {evalResult.questions.map(q => (
                  <tr key={q.id}>
                    <td style={{ fontFamily: 'monospace', fontSize: '0.78rem', fontWeight: 700 }}>{q.id}</td>
                    <td>
                      <span className="source-chip">{q.categorie}</span>
                    </td>
                    <td style={{ maxWidth: 220, fontSize: '0.82rem' }}>
                      <span title={q.question}>
                        {q.question.length > 60 ? q.question.slice(0, 60) + '…' : q.question}
                      </span>
                    </td>
                    <td>
                      <strong style={{ color: scoreColor(q.score), fontSize: '1rem' }}>{q.score}</strong>
                      <span style={{ fontSize: '0.7rem', color: 'var(--muted)' }}>/100</span>
                    </td>
                    <td style={{ fontSize: '0.78rem', color: '#16a34a' }}>
                      {q.keywords_found.length > 0
                        ? q.keywords_found.map(k => <span key={k} className="source-chip" style={{ background: '#dcfce7', color: '#166534' }}>{k}</span>)
                        : <span style={{ color: 'var(--muted)' }}>—</span>}
                    </td>
                    <td style={{ fontSize: '0.78rem', color: '#dc2626' }}>
                      {q.keywords_missing.length > 0
                        ? q.keywords_missing.map(k => <span key={k} className="source-chip" style={{ background: '#fee2e2', color: '#991b1b' }}>{k}</span>)
                        : <span style={{ color: '#16a34a' }}>✓ Tous trouvés</span>}
                    </td>
                    <td style={{ textAlign: 'center', fontSize: '0.85rem' }}>
                      {q.sources_count > 0
                        ? <span style={{ color: '#16a34a', fontWeight: 700 }}>{q.sources_count}</span>
                        : <span style={{ color: '#dc2626' }}>0</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
