import { useState } from 'react'
import OptionList from './OptionList'
import './admin.css'

export default function FiliereCard({
  filiere,
  options = [],
  onEdit,
  onDelete,
  onAddOption,
  onEditOption,
  onDeleteOption,
  onSelect,
  selected = false,
}) {
  const [showOptions, setShowOptions] = useState(false)

  const etablissement = filiere.etablissement?.toUpperCase() || 'IIT'
  const badgeClass = etablissement === 'ISB' ? 'isb' : 'iit'
  const orientationCount = options.filter(option => option.kind === 'orientation').length
  const optionCount = options.length - orientationCount

  return (
    <article
      className={`filiere-card${selected ? ' selected' : ''}`}
      onClick={() => onSelect?.(filiere)}
      aria-pressed={selected}
      role="button"
      tabIndex={0}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect?.(filiere) } }}
    >
      {/* Header */}
      <div className="filiere-card-header">
        <h3 className="filiere-card-title">{filiere.label}</h3>
        <span className={`filiere-card-badge ${badgeClass}`}>{etablissement}</span>
      </div>

      {/* Description */}
      {filiere.description && (
        <p className="filiere-card-desc">{filiere.description}</p>
      )}

      {/* Meta */}
      <div className="filiere-card-meta">
        {filiere.niveau && <span>{filiere.niveau} · </span>}
        <span>
          {orientationCount} orientation{orientationCount !== 1 ? 's' : ''}
          {' · '}
          {optionCount} option{optionCount !== 1 ? 's' : ''}
        </span>
        {' · '}
        <span>{filiere.doc_count ?? 0} document{(filiere.doc_count ?? 0) !== 1 ? 's' : ''} RAG</span>
      </div>

      {/* Toggle options */}
      <button
        type="button"
        className="collapsible-toggle"
        onClick={e => { e.stopPropagation(); setShowOptions(v => !v) }}
        aria-expanded={showOptions}
        aria-label={showOptions ? 'Masquer les orientations et options' : 'Afficher les orientations et options'}
      >
        {showOptions ? '▾' : '▸'} {showOptions ? 'Masquer les parcours' : 'Voir les parcours'}
      </button>

      {/* Options collapsibles */}
      {showOptions && (
        <div onClick={e => e.stopPropagation()} role="presentation">
          <OptionList
            options={options}
            filiereSlug={filiere.slug}
            onAdd={onAddOption}
            onEdit={onEditOption}
            onDelete={onDeleteOption}
          />
        </div>
      )}

      {/* Actions */}
      <div className="filiere-card-actions" onClick={e => e.stopPropagation()} role="presentation">
        <button
          type="button"
          className="button ghost"
          aria-label={`Modifier la filière ${filiere.label}`}
          onClick={() => onEdit?.(filiere)}
        >
          ✎ Modifier
        </button>
        <button
          type="button"
          className="button danger"
          aria-label={`Supprimer la filière ${filiere.label}`}
          onClick={() => onDelete?.(filiere)}
        >
          Supprimer
        </button>
      </div>
    </article>
  )
}
