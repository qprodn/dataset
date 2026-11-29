export type MetaRow = {
  key: string
  value: string
}

export function rowsFromMetadata(metadata: Record<string, string>): MetaRow[] {
  const rows = Object.entries(metadata).map(([key, value]) => ({ key, value }))
  return rows.length === 0 ? [{ key: "", value: "" }] : rows
}

export function metadataFromRows(
  rows: MetaRow[],
): { ok: true; metadata: Record<string, string> } | { ok: false; message: string } {
  const metadata: Record<string, string> = {}
  const seen = new Set<string>()
  for (const row of rows) {
    const keyBlank = row.key.trim() === ""
    const valueBlank = row.value.trim() === ""
    if (keyBlank && valueBlank) continue
    if (keyBlank || valueBlank) {
      return { ok: false, message: "文献 metadata 的键和值要成对填写" }
    }
    if (seen.has(row.key)) {
      return { ok: false, message: "同一篇文献里，metadata 的键不能重复" }
    }
    seen.add(row.key)
    metadata[row.key] = row.value
  }
  return { ok: true, metadata }
}

const ORIGINAL_EXTENSIONS = [".pdf", ".doc", ".docx", ".txt", ".md", ".json", ".jsonl"]

export function acceptedOriginal(filename: string): boolean {
  const lower = filename.toLowerCase()
  return ORIGINAL_EXTENSIONS.some((extension) => lower.endsWith(extension))
}
