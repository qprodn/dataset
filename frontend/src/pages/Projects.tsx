import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { errorMessage, listProjects, type Paged, type Project } from "../api"
import { PageNav } from "../PageNav"

export function Projects() {
  const [page, setPage] = useState(1)
  const [paged, setPaged] = useState<Paged<Project> | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    let cancelled = false
    listProjects(page)
      .then((result) => {
        if (!cancelled) setPaged(result)
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setPaged(null)
          setError(errorMessage(caught))
        }
      })
    return () => {
      cancelled = true
    }
  }, [page])

  const items = paged?.items ?? null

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
      {paged === null && error === "" ? <p className="lead">正在读取项目。</p> : null}
      {paged !== null && paged.items.length === 0 && paged.total === 0 ? (
        <p className="lead">还没有项目。点「新建项目」建第一个。</p>
      ) : null}
      {items?.map((project) => (
        <article className="card project" key={project.id}>
          <Link className="stretch" to={`/projects/${project.id}`}>
            <p className="kicker">进入项目</p>
            <h2>{project.name}</h2>
            <p className="meta-line">{project.literature_count} 篇原始文献</p>
          </Link>
        </article>
      ))}
      {paged !== null && paged.total > 0 ? (
        <PageNav
          page={page}
          pageSize={paged.page_size}
          total={paged.total}
          onPage={setPage}
        />
      ) : null}
    </>
  )
}
