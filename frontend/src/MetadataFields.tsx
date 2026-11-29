import type { MetaRow } from "./metadata"

type MetadataFieldsProps = {
  rows: MetaRow[]
  onChange: (rows: MetaRow[]) => void
}

export function MetadataFields({ rows, onChange }: MetadataFieldsProps) {
  function update(index: number, patch: Partial<MetaRow>) {
    onChange(rows.map((row, rowIndex) => (rowIndex === index ? { ...row, ...patch } : row)))
  }

  function remove(index: number) {
    const next = rows.filter((_, rowIndex) => rowIndex !== index)
    onChange(next.length === 0 ? [{ key: "", value: "" }] : next)
  }

  return (
    <div className="meta-block">
      <p>文献 metadata</p>
      {rows.map((row, index) => (
        <div className="meta-grid" key={index}>
          <input
            type="text"
            aria-label={`键 ${index + 1}`}
            value={row.key}
            onChange={(event) => update(index, { key: event.target.value })}
          />
          <input
            type="text"
            aria-label={`值 ${index + 1}`}
            value={row.value}
            onChange={(event) => update(index, { value: event.target.value })}
          />
          <button type="button" className="btn" onClick={() => remove(index)}>
            移除
          </button>
        </div>
      ))}
      <button
        type="button"
        className="btn"
        onClick={() => onChange([...rows, { key: "", value: "" }])}
      >
        增加一行
      </button>
    </div>
  )
}
