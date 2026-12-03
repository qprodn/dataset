import { withBlankRow, type MetaRow } from "./metadata"

type MetadataFieldsProps = {
  rows: MetaRow[]
  onChange: (rows: MetaRow[]) => void
  title?: string
}

export function MetadataFields({ rows, onChange, title = "文献 metadata" }: MetadataFieldsProps) {
  function update(index: number, patch: Partial<MetaRow>) {
    onChange(rows.map((row, rowIndex) => (rowIndex === index ? { ...row, ...patch } : row)))
  }

  function remove(index: number) {
    onChange(withBlankRow(rows.filter((_, rowIndex) => rowIndex !== index)))
  }

  return (
    <div className="meta-block">
      <p>{title}</p>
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
