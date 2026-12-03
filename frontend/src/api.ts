export type Literature = {
  id: string
  name: string
  metadata: Record<string, string>
  original_id: string
  created_at: string
  updated_at: string
}

export type Project = {
  id: string
  name: string
  created_at: string
  literature_count: number
}

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return "现在连不上后端"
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
  return readJson(
    await request("/literature", {
      method: "POST",
      body: originalForm(name, metadata, original),
    }),
  )
}

export async function listProjectLiterature(
  projectId: string,
  params?: URLSearchParams,
): Promise<Literature[]> {
  const query = params?.toString() ?? ""
  const suffix = query === "" ? "" : `?${query}`
  return readJson(await request(`/projects/${projectId}/literature${suffix}`))
}

export async function getProjectLiterature(
  projectId: string,
  id: string,
): Promise<Literature> {
  return readJson(await request(`/projects/${projectId}/literature/${id}`))
}

export async function importLiterature(
  projectId: string,
  name: string,
  metadata: Record<string, string>,
  original: File,
): Promise<Literature> {
  return readJson(
    await request(`/projects/${projectId}/literature`, {
      method: "POST",
      body: originalForm(name, metadata, original),
    }),
  )
}

export async function updateLiterature(
  id: string,
  name: string,
  metadata: Record<string, string>,
): Promise<Literature> {
  return patchLiterature(`/literature/${id}`, name, metadata)
}

export async function deleteLiterature(id: string): Promise<void> {
  await removeLiterature(`/literature/${id}`)
}

export async function updateProjectLiterature(
  projectId: string,
  id: string,
  name: string,
  metadata: Record<string, string>,
): Promise<Literature> {
  return patchLiterature(`/projects/${projectId}/literature/${id}`, name, metadata)
}

export async function deleteProjectLiterature(
  projectId: string,
  id: string,
): Promise<void> {
  await removeLiterature(`/projects/${projectId}/literature/${id}`)
}

export async function listProjects(): Promise<Project[]> {
  return readJson(await request("/projects"))
}

export async function createProject(name: string): Promise<Project> {
  return readJson(
    await request("/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  )
}

export async function getProject(id: string): Promise<Project> {
  return readJson(await request(`/projects/${id}`))
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError("现在连不上后端", 0)
  }
  if (response.ok) return response
  throw new ApiError(await errorDetail(response), response.status)
}

async function errorDetail(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json()
    if (isRecord(body) && typeof body.detail === "string") return body.detail
  } catch {
    return "后端没有完成这次请求"
  }
  return "后端没有完成这次请求"
}

async function patchLiterature(
  path: string,
  name: string,
  metadata: Record<string, string>,
): Promise<Literature> {
  return readJson(
    await request(path, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, metadata }),
    }),
  )
}

async function removeLiterature(path: string): Promise<void> {
  await request(path, { method: "DELETE" })
}

async function readJson<T>(response: Response): Promise<T> {
  return (await response.json()) as T
}

function originalForm(
  name: string,
  metadata: Record<string, string>,
  original: File,
): FormData {
  const body = new FormData()
  body.set("name", name)
  body.set("metadata", JSON.stringify(metadata))
  body.set("original", original)
  return body
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null
}
