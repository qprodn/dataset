import { useEffect, useState } from "react"
import { Link, NavLink, Outlet, useParams } from "react-router-dom"
import { ApiError, errorMessage, getProject, type Project } from "../api"
import { MissingPage } from "./MissingPage"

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
      </header>
      <main className="wrap">
        <Outlet />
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
