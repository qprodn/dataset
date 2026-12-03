import { useEffect, useState, type FormEvent } from "react"
import { Link, useParams, useSearchParams } from "react-router-dom"
import { errorMessage, listProjectLiterature, type Literature } from "../api"
import { MetadataFields } from "../MetadataFields"
import { formatMetadata } from "../metadata"
import {
  conditionRows,
  literaturePath,
  literatureSearch,
  searchHasConstraint,
  validatedSearch,
  type MetadataCondition,
} from "../literatureSearch"

const CONDITION_TITLE = "文献 metadata 条件（左键右值，都填，精确匹配；多行要同时满足）"

export function ProjectLiterature() {
  const { projectId = "" } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const queryString = searchParams.toString()
  const applied = literatureSearch(searchParams)
  const [name, setName] = useState(applied.name)
  const [rows, setRows] = useState<MetadataCondition[]>(() => conditionRows(applied))
  const [hasKeys, setHasKeys] = useState(applied.hasKeys)
  const [items, setItems] = useState<Literature[] | null>(null)
  const [error, setError] = useState("")
  const [formError, setFormError] = useState("")
  const listPath = `/projects/${projectId}/literature`

  useEffect(() => {
    const params = new URLSearchParams(queryString)
    const next = literatureSearch(params)
    setName(next.name)
    setRows(conditionRows(next))
    setHasKeys(next.hasKeys)
    const parsed = validatedSearch(next)
    if (!parsed.ok) {
      setFormError(parsed.message)
      setItems(null)
      setError("")
      return
    }
    setFormError("")
    let cancelled = false
    listProjectLiterature(projectId, parsed.params)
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
  }, [projectId, queryString])

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const parsed = validatedSearch({ name, conditions: rows, hasKeys })
    if (!parsed.ok) {
      setFormError(parsed.message)
      setItems(null)
      setError("")
      return
    }
    setFormError("")
    if (parsed.params.toString() === queryString) {
      setError("")
      listProjectLiterature(projectId, parsed.params)
        .then(setItems)
        .catch((caught: unknown) => {
          setItems(null)
          setError(errorMessage(caught))
        })
      return
    }
    setSearchParams(parsed.params)
  }

  const constrained = searchHasConstraint(applied) && formError === ""
  const showNoLiterature = items !== null && items.length === 0 && !constrained
  const showNoMatch = items !== null && items.length === 0 && constrained

  return (
    <>
      <div className="page-head">
        <div>
          <h1>文献</h1>
          <p className="lead">这个项目自己的原始文献。导入不切出文本块。</p>
        </div>
        <Link className="btn primary" to={`${listPath}/import`}>
          导入
        </Link>
      </div>
      <form className="search" onSubmit={onSubmit}>
        <label>
          文献名称
          <input type="text" value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          有这个键（可多个，用逗号隔开；可以不填）
          <input
            type="text"
            value={hasKeys}
            onChange={(event) => setHasKeys(event.target.value)}
          />
        </label>
        <MetadataFields rows={rows} onChange={setRows} title={CONDITION_TITLE} />
        <div className="btn-row">
          <button className="btn primary" type="submit">
            检索
          </button>
          <Link className="btn" to={listPath}>
            清除
          </Link>
        </div>
        {formError ? <p className="miss">{formError}</p> : null}
      </form>
      {error ? <p className="miss">{error}</p> : null}
      {items === null && error === "" && formError === "" ? (
        <p className="lead">正在读取文献。</p>
      ) : null}
      {showNoLiterature ? (
        <p className="lead">这个项目还没有原始文献，点「导入」导入第一篇。</p>
      ) : null}
      {showNoMatch ? <p className="lead">没有符合检索的文献。</p> : null}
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
                  <td>
                    <Link to={literaturePath(`${listPath}/${literature.id}`, searchParams)}>
                      {literature.name}
                    </Link>
                  </td>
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
