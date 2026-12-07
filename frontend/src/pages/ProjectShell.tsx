import { useCallback, useEffect, useState } from "react"
import { Link, NavLink, Outlet, useParams } from "react-router-dom"
import {
  ApiError,
  errorMessage,
  getProject,
  listProjectModels,
  selectProjectModel,
  type Project,
  type ProjectModel,
} from "../api"
import { MissingPage } from "./MissingPage"

// 顶栏和设置页共用同一份项目与模型：设置页改完模型后，顶栏立即跟着变。
export type ProjectShellContext = {
  project: Project
  updateProject: (project: Project) => void
  models: ProjectModel[] | null
  modelsError: string
  reloadModels: () => Promise<void>
}

export const PROJECT_TABS = [
  { slug: "literature", label: "文献" },
  { slug: "chunks", label: "文本块" },
  { slug: "questions", label: "问题" },
  { slug: "dataset", label: "数据集" },
  { slug: "preference", label: "偏好样本" },
  { slug: "eval", label: "评测题" },
  { slug: "export", label: "导出" },
  { slug: "settings", label: "设置" },
] as const

export function ProjectShell() {
  const { projectId = "" } = useParams()
  const [project, setProject] = useState<Project | null>(null)
  const [missing, setMissing] = useState(false)
  const [error, setError] = useState("")
  const [models, setModels] = useState<ProjectModel[] | null>(null)
  const [modelsError, setModelsError] = useState("")
  const [switching, setSwitching] = useState(false)
  const [switchError, setSwitchError] = useState("")

  useEffect(() => {
    let cancelled = false
    getProject(projectId)
      .then((found) => {
        if (cancelled) return
        setProject(found)
      })
      .catch((caught: unknown) => {
        if (cancelled) return
        if (caught instanceof ApiError && caught.status === 404) {
          setMissing(true)
          return
        }
        setError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId])

  useEffect(() => {
    let cancelled = false
    listProjectModels(projectId)
      .then((found) => {
        if (!cancelled) setModels(found)
      })
      .catch((caught: unknown) => {
        if (!cancelled) setModelsError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId])

  const reloadModels = useCallback(async () => {
    try {
      const found = await listProjectModels(projectId)
      setModels(found)
      setModelsError("")
    } catch (caught) {
      setModelsError(errorMessage(caught))
    }
  }, [projectId])

  async function switchModel(modelId: string) {
    if (project === null || modelId === "" || modelId === project.selected_model_id) return
    setSwitching(true)
    setSwitchError("")
    try {
      const updated = await selectProjectModel(project.id, modelId)
      setProject(updated)
    } catch (caught) {
      setSwitchError(errorMessage(caught))
    } finally {
      setSwitching(false)
    }
  }

  if (missing) {
    return (
      <>
        <h1>这个项目不存在</h1>
        <p className="lead">
          <Link to="/">返回项目列表</Link>
        </p>
      </>
    )
  }

  if (!project) {
    return error ? <p className="miss">{error}</p> : <p className="lead">正在读取项目。</p>
  }

  const selectedModelId = models?.some((model) => model.id === project.selected_model_id)
    ? project.selected_model_id
    : null

  return (
    <>
      <header className="topbar">
        <Link className="brand" to="/" title="返回项目列表">
          {project.name}
        </Link>
        <nav className="tabs" aria-label="项目">
          {PROJECT_TABS.map((tab) => (
            <NavLink key={tab.slug} to={`/projects/${project.id}/${tab.slug}`}>
              {tab.label}
            </NavLink>
          ))}
        </nav>
        <div className="model-switch">
          <span>本次使用的模型</span>
          {models === null ? (
            modelsError ? (
              <span className="miss">{modelsError}</span>
            ) : (
              <span>正在读取模型。</span>
            )
          ) : models.length === 0 ? (
            <>
              <select aria-label="本次使用的模型" disabled>
                <option>还没有模型</option>
              </select>
              <Link to={`/projects/${project.id}/settings`}>去设置页添加</Link>
            </>
          ) : (
            <select
              aria-label="本次使用的模型"
              value={selectedModelId ?? ""}
              disabled={switching}
              onChange={(event) => {
                void switchModel(event.target.value)
              }}
            >
              {selectedModelId === null ? (
                <option value="" disabled>
                  未选中
                </option>
              ) : null}
              {models.map((model) => (
                <option key={model.id} value={model.id}>
                  {model.name}
                </option>
              ))}
            </select>
          )}
          {switchError ? (
            <span className="miss" role="alert">
              {switchError}
            </span>
          ) : null}
        </div>
      </header>
      <main className="wrap">
        <Outlet
          context={{
            project,
            updateProject: setProject,
            models,
            modelsError,
            reloadModels,
          } satisfies ProjectShellContext}
        />
      </main>
    </>
  )
}

export function ProjectTab() {
  const { tab } = useParams()
  const current = PROJECT_TABS.find((entry) => entry.slug === tab)
  if (!current) return <MissingPage />
  return (
    <div className="page-head">
      <h1>{current.label}</h1>
      <p className="lead">还没做。</p>
    </div>
  )
}
