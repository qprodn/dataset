import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { errorMessage, listProjects, type Paged, type Project } from "../api"
import { DeleteProjectDialog } from "../DeleteProjectDialog"
import { PageNav } from "../PageNav"

export function Projects() {
  const [page, setPage] = useState(1)
  const [paged, setPaged] = useState<Paged<Project> | null>(null)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [deleting, setDeleting] = useState<Project | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let cancelled = false
    listProjects(page)
      .then((result) => {
        if (!cancelled) {
          setPaged(result)
          setError("")
        }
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
  }, [page, version])

  function reread() {
    setVersion((current) => current + 1)
  }

  function deleted(project: Project) {
    setDeleting(null)
    setNotice(`已删除《${project.name}》。`)
    // 删的是本页最后一条就退回上一页，否则重读当前页，以服务端为准。
    if (paged?.items.length === 1 && page > 1) setPage(page - 1)
    else reread()
  }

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
      {notice ? <p className="hint">{notice}</p> : null}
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
          <div className="project-actions">
            <button
              className="btn danger"
              type="button"
              onClick={() => setDeleting(project)}
            >
              删除项目
            </button>
          </div>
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
      {deleting ? (
        <DeleteProjectDialog
          project={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={deleted}
        />
      ) : null}
    </>
  )
}
