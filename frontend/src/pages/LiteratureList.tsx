import { useEffect, useState, type FormEvent } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { errorMessage, listLiterature, type Literature } from "../api"
import { MetadataFields } from "../MetadataFields"
import {
  conditionRows,
  literaturePath,
  literatureSearch,
  searchHasConstraint,
  validatedSearch,
  type MetadataCondition,
} from "../literatureSearch"

const CONDITION_TITLE = "文献 metadata 条件（左键右值，都填，精确匹配；多行要同时满足）"

export function LiteratureList() {
  const [searchParams, setSearchParams] = useSearchParams()
  const queryString = searchParams.toString()
  const applied = literatureSearch(searchParams)
  const [name, setName] = useState(applied.name)
  const [rows, setRows] = useState<MetadataCondition[]>(() => conditionRows(applied))
  const [hasKeys, setHasKeys] = useState(applied.hasKeys)
  const [items, setItems] = useState<Literature[] | null>(null)
  const [error, setError] = useState("")
  const [formError, setFormError] = useState("")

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
    listLiterature(parsed.params)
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
  }, [queryString])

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
      listLiterature(parsed.params)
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
  const showEmptyLibrary = items !== null && items.length === 0 && !constrained
  const showNoMatch = items !== null && items.length === 0 && constrained

  return (
    <>
      <div className="page-head">
        <div>
          <h1>文献库</h1>
          <p className="lead">全库一份。这里保存文献名称、原件和文献 metadata。</p>
        </div>
        <Link className="btn primary" to="/literature/import">
          入库
        </Link>
      </div>
      <form className="search" onSubmit={onSubmit}>
        <label>
          文献名称
          <input type="text" value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          有这个键（可多个，用逗号隔开；可以不填）
          <input type="text" value={hasKeys} onChange={(event) => setHasKeys(event.target.value)} />
        </label>
        <MetadataFields rows={rows} onChange={setRows} title={CONDITION_TITLE} />
        <div className="btn-row">
          <button className="btn primary" type="submit">
            检索
          </button>
          <Link className="btn" to="/literature">
            清除
          </Link>
        </div>
        {formError ? <p className="miss">{formError}</p> : null}
      </form>
      {error ? <p className="miss">{error}</p> : null}
      {showEmptyLibrary ? <p className="lead">文献库还是空的。</p> : null}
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
                    <Link to={literaturePath(`/literature/${literature.id}`, searchParams)}>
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

function formatMetadata(metadata: Record<string, string>): string {
  const text = Object.entries(metadata)
    .map(([key, value]) => `${key} ${value}`)
    .join(" · ")
  return text === "" ? "没有" : text
}
