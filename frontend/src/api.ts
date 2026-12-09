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

// 项目级块列表比单篇文献的块多两个字段：问题数和当前文献名称。
export type ProjectChunk = Chunk & {
  question_count: number
  literature_name: string | null
}

export type QuestionGaPair = {
  id: string
  genre_title: string
  audience_title: string
}

export type Question = {
  id: string
  project_id: string
  chunk_id: string
  text: string
  ga_pair: QuestionGaPair | null
  source_name: string
  literature_name: string | null
  created_at: string
}

// 一次生成里某一对 GA 的结果；没有启用对时接口返回空数组。
export type GeneratedPair = {
  ga_pair_id: string | null
  ok: boolean
  error: string | null
}

export type QuestionGeneration = {
  questions: Question[]
  pairs: GeneratedPair[]
  requested_count: number
  created_count: number
}

export type Project = {
  id: string
  name: string
  created_at: string
  literature_count: number
  selected_model_id: string | null
}

export type ProjectModel = {
  id: string
  project_id: string
  name: string
  base_url: string
  model_name: string
  created_at: string
  updated_at: string
}

// 新建模型要四个字段都填；改模型时没出现的字段不改，api_key 留空表示不改。
export type ModelInput = {
  name: string
  base_url: string
  api_key: string
  model_name: string
}

export type ModelChanges = {
  name?: string
  base_url?: string
  api_key?: string
  model_name?: string
}

export type QuestionLanguage = "source" | "zh" | "en"

export type ProjectSettings = {
  question_prompt: string
  question_prompt_customized: boolean
  question_language: QuestionLanguage
}

export type ConnectivityResult = {
  ok: boolean
  latency_ms: number
}

export type GaPair = {
  id: string
  project_id: string
  literature_id: string
  pair_number: number
  genre_title: string
  genre_desc: string
  audience_title: string
  audience_desc: string
  is_active: boolean
  created_at: string
  updated_at: string
}

// 保存整组时每一对只带这五个字段；数组顺序就是保存后的 pair_number 顺序。
export type GaPairFields = {
  genre_title: string
  genre_desc: string
  audience_title: string
  audience_desc: string
  is_active: boolean
}

export type GaPairMode = "append" | "overwrite"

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

// 项目级块列表：跨文献，按文献编号和块编号升序；has_questions=false 只看还没有问题的块。
export async function listProjectChunksPaged(
  projectId: string,
  params?: URLSearchParams,
): Promise<Paged<ProjectChunk>> {
  const query = params?.toString() ?? ""
  const suffix = query === "" ? "" : `?${query}`
  return readJson(await request(`/projects/${projectId}/chunks${suffix}`))
}

// 问题列表：按 id 升序；literature_id / chunk_id / q 可以组合。
export async function listQuestions(
  projectId: string,
  params?: URLSearchParams,
): Promise<Paged<Question>> {
  const query = params?.toString() ?? ""
  const suffix = query === "" ? "" : `?${query}`
  return readJson(await request(`/projects/${projectId}/questions${suffix}`))
}

// count 为 null 时不带这个键，由服务端按块的正文长度算。
export async function generateQuestions(
  projectId: string,
  chunkId: string,
  count: number | null,
): Promise<QuestionGeneration> {
  return readJson(
    await request(`/projects/${projectId}/chunks/${chunkId}/questions/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(count === null ? {} : { count }),
    }),
  )
}

export async function createQuestion(
  projectId: string,
  chunkId: string,
  text: string,
): Promise<Question> {
  return readJson(
    await request(`/projects/${projectId}/questions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chunk_id: chunkId, text }),
    }),
  )
}

export async function updateQuestion(
  projectId: string,
  questionId: string,
  text: string,
): Promise<Question> {
  return readJson(
    await request(`/projects/${projectId}/questions/${questionId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }),
  )
}

export async function deleteQuestion(
  projectId: string,
  questionId: string,
): Promise<void> {
  await request(`/projects/${projectId}/questions/${questionId}`, { method: "DELETE" })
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

export async function listGaPairs(
  projectId: string,
  literatureId: string,
): Promise<GaPair[]> {
  return readJson(
    await request(`/projects/${projectId}/literature/${literatureId}/ga-pairs`),
  )
}

// 整组替换：旧的 GA 对连同 id 一起消失，已有问题的 ga_pair_id 由服务端置空。
export async function replaceGaPairs(
  projectId: string,
  literatureId: string,
  pairs: GaPairFields[],
): Promise<GaPair[]> {
  return readJson(
    await request(`/projects/${projectId}/literature/${literatureId}/ga-pairs`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pairs }),
    }),
  )
}

// append 在现有对后面加 5 对；overwrite 先清空整组再写 5 对。
export async function generateGaPairs(
  projectId: string,
  literatureId: string,
  mode: GaPairMode,
): Promise<GaPair[]> {
  return readJson(
    await request(
      `/projects/${projectId}/literature/${literatureId}/ga-pairs/generate`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      },
    ),
  )
}

export async function setGaPairActive(
  projectId: string,
  literatureId: string,
  gaPairId: string,
  isActive: boolean,
): Promise<GaPair> {
  return readJson(
    await request(
      `/projects/${projectId}/literature/${literatureId}/ga-pairs/${gaPairId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: isActive }),
      },
    ),
  )
}

export async function deleteGaPair(
  projectId: string,
  literatureId: string,
  gaPairId: string,
): Promise<void> {
  await request(
    `/projects/${projectId}/literature/${literatureId}/ga-pairs/${gaPairId}`,
    { method: "DELETE" },
  )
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

// 界面只做逻辑删除；forceDel 留给接口调用方彻底删除，不在页面里露出来。
export async function deleteProject(id: string, forceDel = false): Promise<void> {
  await request(`/projects/${id}?force_del=${forceDel}`, { method: "DELETE" })
}

export async function getProjectSettings(projectId: string): Promise<ProjectSettings> {
  return readJson(await request(`/projects/${projectId}/settings`))
}

export async function updateProjectSettings(
  projectId: string,
  changes: { question_prompt?: string; question_language?: QuestionLanguage },
): Promise<ProjectSettings> {
  return readJson(
    await request(`/projects/${projectId}/settings`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes),
    }),
  )
}

export async function resetProjectQuestionPrompt(projectId: string): Promise<void> {
  await request(`/projects/${projectId}/settings/question-prompt`, { method: "DELETE" })
}

export async function listProjectModels(projectId: string): Promise<ProjectModel[]> {
  return readJson(await request(`/projects/${projectId}/models`))
}

export async function createProjectModel(
  projectId: string,
  input: ModelInput,
): Promise<ProjectModel> {
  return readJson(
    await request(`/projects/${projectId}/models`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    }),
  )
}

export async function updateProjectModel(
  projectId: string,
  modelId: string,
  changes: ModelChanges,
): Promise<ProjectModel> {
  return readJson(
    await request(`/projects/${projectId}/models/${modelId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(changes),
    }),
  )
}

export async function deleteProjectModel(projectId: string, modelId: string): Promise<void> {
  await request(`/projects/${projectId}/models/${modelId}`, { method: "DELETE" })
}

export async function testProjectModel(
  projectId: string,
  modelId: string,
): Promise<ConnectivityResult> {
  return readJson(
    await request(`/projects/${projectId}/models/${modelId}/test`, { method: "POST" }),
  )
}

export async function selectProjectModel(
  projectId: string,
  modelId: string,
): Promise<Project> {
  return readJson(
    await request(`/projects/${projectId}/selected-model`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_id: modelId }),
    }),
  )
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
