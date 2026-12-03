import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { errorMessage, listProjects, type Project } from "../api"

export function Projects() {
  const [items, setItems] = useState<Project[] | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    let cancelled = false
    listProjects()
      .then((projects) => {
        if (!cancelled) setItems(projects)
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setItems(null)
          setError(errorMessage(caught))
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <>
      <div className="page-head stack">
        <div className="title-row">
          <h1>项目</h1>
          <Link className="btn primary" to="/projects/new">
            新建项目
          </Link>
        </div>
        <p className="lead">项目在这里。原始文献、文本块、问题和各种导出都在项目里面。</p>
      </div>
      {error ? <p className="miss">{error}</p> : null}
      {items !== null && items.length === 0 ? <p className="lead">还没有项目。点「新建项目」建第一个。</p> : null}
      {items?.map((project) => (
        <article className="card project" key={project.id}>
          <Link className="stretch" to={`/projects/${project.id}`}>
            <p className="kicker">进入项目</p>
            <h2>{project.name}</h2>
            <p className="meta-line">创建 {formatTime(project.created_at)}</p>
          </Link>
        </article>
      ))}
    </>
  )
}

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date)
}
