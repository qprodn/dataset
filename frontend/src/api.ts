export type Literature = {
  id: string
  name: string
  metadata: Record<string, string>
  original_id: string
  created_at: string
  updated_at: string
}

export type Chunk = {
  id: string
  project_id: string
  literature_id: string
  source_name: string
  content: string
  metadata: Record<string, string>
  created_at: string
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

// 列表接口的分页响应：两个列表接口共用这个形状。
export type Paged<T> = {
  items: T[]
  total: number
  page: number
  page_size: number
}

export async function listProjectLiterature(
  projectId: string,
  params?: URLSearchParams,
): Promise<Paged<Literature>> {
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

export async function listProjectChunks(
  projectId: string,
  literatureId: string,
): Promise<Chunk[]> {
  return readJson(
    await request(`/projects/${projectId}/literature/${literatureId}/chunks`),
  )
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

export async function updateProjectLiterature(
  projectId: string,
  id: string,
  name: string,
  metadata: Record<string, string>,
): Promise<Literature> {
  return readJson(
    await request(`/projects/${projectId}/literature/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, metadata }),
    }),
  )
}

export async function deleteProjectLiterature(
  projectId: string,
  id: string,
  keepChunks: boolean,
): Promise<void> {
  // 界面总是显式写 keep_chunks：留不留文本块由人在确认框里定，不吃接口的默认值。
  await request(`/projects/${projectId}/literature/${id}?keep_chunks=${keepChunks}`, {
    method: "DELETE",
  })
}

export async function listProjects(page = 1): Promise<Paged<Project>> {
  return readJson(await request(`/projects?page=${page}`))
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

// 接口地址都带上站点的基础路径（见 vite.config.ts 的 base）和接口入口 /api，页面地址不带 /api。
const BASE_PATH = import.meta.env.BASE_URL.replace(/\/$/, "")

export function apiUrl(path: string): string {
  return `${BASE_PATH}/api${path}`
}

export function literatureOriginalUrl(projectId: string, literatureId: string): string {
  return apiUrl(`/projects/${projectId}/literature/${literatureId}/original`)
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), init)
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
