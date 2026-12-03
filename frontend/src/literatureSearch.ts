import { PAIR_MESSAGE, withBlankRow, type MetaRow } from "./metadata"

export type MetadataCondition = MetaRow

export type LiteratureSearch = {
  name: string
  conditions: MetadataCondition[]
  hasKeys: string
}

export function literatureSearch(params: URLSearchParams): LiteratureSearch {
  const keys = params.getAll("metadata_key")
  const values = params.getAll("metadata_value")
  const conditions = Array.from({ length: Math.max(keys.length, values.length) }, (_, index) => ({
    key: keys[index] ?? "",
    value: values[index] ?? "",
  }))
  return {
    name: params.get("name") ?? "",
    conditions,
    hasKeys: params.getAll("metadata_has").join(", "),
  }
}

export function conditionRows(search: LiteratureSearch): MetadataCondition[] {
  return withBlankRow(search.conditions)
}

export function literaturePath(pathname: string, params: URLSearchParams): string {
  const query = params.toString()
  return query === "" ? pathname : `${pathname}?${query}`
}

export function validatedSearch(
  search: LiteratureSearch,
): { ok: true; params: URLSearchParams } | { ok: false; message: string } {
  const name = search.name.trim()
  const params = new URLSearchParams()
  if (name !== "") params.set("name", name)
  for (const condition of search.conditions) {
    const keyBlank = condition.key.trim() === ""
    const valueBlank = condition.value.trim() === ""
    if (keyBlank && valueBlank) continue
    if (keyBlank || valueBlank) return { ok: false, message: PAIR_MESSAGE }
    params.append("metadata_key", condition.key)
    params.append("metadata_value", condition.value)
  }
  for (const key of splitKeys(search.hasKeys)) {
    params.append("metadata_has", key)
  }
  return { ok: true, params }
}

export function searchHasConstraint(search: LiteratureSearch): boolean {
  return (
    search.name.trim() !== "" ||
    search.conditions.some(
      (condition) => condition.key.trim() !== "" || condition.value.trim() !== "",
    ) ||
    splitKeys(search.hasKeys).length > 0
  )
}

function splitKeys(text: string): string[] {
  return text
    .split(/[,，]/)
    .map((key) => key.trim())
    .filter((key) => key !== "")
}
