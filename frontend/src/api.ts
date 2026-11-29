export type Literature = {
  id: string
  name: string
  metadata: Record<string, string>
  original_id: string
  created_at: string
  updated_at: string
}

export class LiteratureError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof LiteratureError) return error.message
  return "现在连不上文献库"
}

export async function listLiterature(params?: URLSearchParams): Promise<Literature[]> {
  const query = params?.toString() ?? ""
  const path = query === "" ? "/literature" : `/literature?${query}`
  return readJson(await request(path))
}

export async function getLiterature(id: string): Promise<Literature> {
  return readJson(await request(`/literature/${id}`))
}

export async function ingestLiterature(
  name: string,
  metadata: Record<string, string>,
  original: File,
): Promise<Literature> {
  const body = new FormData()
  body.set("name", name)
  body.set("metadata", JSON.stringify(metadata))
  body.set("original", original)
  return readJson(await request("/literature", { method: "POST", body }))
}

export async function updateLiterature(
  id: string,
  name: string,
  metadata: Record<string, string>,
): Promise<Literature> {
  return readJson(
    await request(`/literature/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, metadata }),
    }),
  )
}

export async function deleteLiterature(id: string): Promise<void> {
  await request(`/literature/${id}`, { method: "DELETE" })
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new LiteratureError("现在连不上文献库", 0)
  }
  if (response.ok) return response
  throw new LiteratureError(await errorDetail(response), response.status)
}

async function errorDetail(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json()
    if (isRecord(body) && typeof body.detail === "string") return body.detail
  } catch {
    return "文献库没有完成这次请求"
  }
  return "文献库没有完成这次请求"
}

async function readJson<T>(response: Response): Promise<T> {
  return (await response.json()) as T
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null
}
