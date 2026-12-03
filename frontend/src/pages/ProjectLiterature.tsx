import { useEffect, useState } from "react"
import { Link, useParams } from "react-router-dom"
import { errorMessage, listProjectLiterature, type Literature } from "../api"
import { formatMetadata } from "../metadata"

export function ProjectLiterature() {
  const { projectId = "" } = useParams()
  const [items, setItems] = useState<Literature[] | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    let cancelled = false
    listProjectLiterature(projectId)
      .then((literature) => {
        if (!cancelled) setItems(literature)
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
  }, [projectId])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>文献</h1>
          <p className="lead">这个项目自己的原始文献。导入不切出文本块。</p>
        </div>
        <Link className="btn primary" to={`/projects/${projectId}/literature/import`}>
          导入
        </Link>
      </div>
      {error ? <p className="miss">{error}</p> : null}
      {items === null && error === "" ? <p className="lead">正在读取文献。</p> : null}
      {items !== null && items.length === 0 ? (
        <p className="lead">这个项目还没有原始文献，点「导入」导入第一篇。</p>
      ) : null}
      {items && items.length > 0 ? (
        <div className="table-card">
          <table>
            <thead>
              <tr>
                <th scope="col">文献</th>
                <th scope="col">文献 metadata</th>
              </tr>
            </thead>
            <tbody>
              {items.map((literature) => (
                <tr key={literature.id}>
                  <td>{literature.name}</td>
                  <td>{formatMetadata(literature.metadata)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </>
  )
}
