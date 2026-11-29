export type LiteratureSearch = {
  name: string
  metadataKey: string
  metadataValue: string
}

const PAIR_MESSAGE = "文献 metadata 的键和值要成对填写"

export function literatureSearch(params: URLSearchParams): LiteratureSearch {
  return {
    name: params.get("name") ?? "",
    metadataKey: params.get("metadata_key") ?? "",
    metadataValue: params.get("metadata_value") ?? "",
  }
}

export function literaturePath(pathname: string, params: URLSearchParams): string {
  const query = params.toString()
  return query === "" ? pathname : `${pathname}?${query}`
}

export function validatedSearch(
  search: LiteratureSearch,
): { ok: true; params: URLSearchParams } | { ok: false; message: string } {
  const name = search.name.trim()
  const keyBlank = search.metadataKey.trim() === ""
  const valueBlank = search.metadataValue.trim() === ""
  if (keyBlank !== valueBlank) return { ok: false, message: PAIR_MESSAGE }
  const params = new URLSearchParams()
  if (name !== "") params.set("name", name)
  if (!keyBlank) {
    params.set("metadata_key", search.metadataKey)
    params.set("metadata_value", search.metadataValue)
  }
  return { ok: true, params }
}

export function searchHasConstraint(search: LiteratureSearch): boolean {
  return (
    search.name.trim() !== "" ||
    search.metadataKey.trim() !== "" ||
    search.metadataValue.trim() !== ""
  )
}
