import './admin.css'

function ItemActions({ item, filiereSlug, onEdit, onDelete }) {
  return (
    <div className="option-item-actions">
      <button
        type="button"
        className="icon-button"
        aria-label={`Modifier ${item.label}`}
        title="Modifier"
        onClick={() => onEdit?.(filiereSlug, item)}
      >
        ✎
      </button>
      <button
        type="button"
        className="icon-button"
        aria-label={`Supprimer ${item.label}`}
        title="Supprimer"
        onClick={() => onDelete?.(filiereSlug, item)}
      >
        ✕
      </button>
    </div>
  )
}

function OptionItem({ option, filiereSlug, onEdit, onDelete }) {
  return (
    <div className="option-item">
      <div className="option-item-info">
        <div className="option-item-label">{option.label}</div>
        {option.description && <div className="option-item-desc">{option.description}</div>}
      </div>
      <ItemActions item={option} filiereSlug={filiereSlug} onEdit={onEdit} onDelete={onDelete} />
    </div>
  )
}

export default function OptionList({
  options = [],
  filiereSlug,
  onAdd,
  onEdit,
  onDelete,
}) {
  const orientations = options.filter(option => option.kind === 'orientation' && !option.parent_id)
  const directOptions = options.filter(option => option.kind !== 'orientation' && !option.parent_id)

  return (
    <div className="option-list">
      <div className="option-list-header">
        <span className="option-list-title">Orientations et options ({options.length})</span>
        <div className="option-list-actions">
          <button type="button" className="button ghost" onClick={() => onAdd?.(filiereSlug, 'orientation')}>
            + Orientation
          </button>
          <button type="button" className="button ghost" onClick={() => onAdd?.(filiereSlug, 'option')}>
            + Option
          </button>
        </div>
      </div>

      {orientations.map(orientation => {
        const children = options.filter(option => option.parent_id === orientation.id)
        return (
          <section className="orientation-item" key={orientation.id}>
            <div className="option-item">
              <div className="option-item-info">
                <div className="option-item-label">{orientation.label}</div>
                {orientation.description && <div className="option-item-desc">{orientation.description}</div>}
              </div>
              <div className="option-item-actions">
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => onAdd?.(filiereSlug, 'option', orientation)}
                >
                  + Option
                </button>
                <ItemActions item={orientation} filiereSlug={filiereSlug} onEdit={onEdit} onDelete={onDelete} />
              </div>
            </div>
            {children.length > 0 && (
              <div className="orientation-children" aria-label={`Options de ${orientation.label}`}>
                {children.map(option => (
                  <OptionItem
                    key={option.id}
                    option={option}
                    filiereSlug={filiereSlug}
                    onEdit={onEdit}
                    onDelete={onDelete}
                  />
                ))}
              </div>
            )}
          </section>
        )
      })}

      {directOptions.map(option => (
        <OptionItem
          key={option.id}
          option={option}
          filiereSlug={filiereSlug}
          onEdit={onEdit}
          onDelete={onDelete}
        />
      ))}

      {options.length === 0 && (
        <p className="option-list-empty">Aucune orientation ou option configurée.</p>
      )}
    </div>
  )
}
