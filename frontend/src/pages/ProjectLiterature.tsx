import { useEffect, useState, type FormEvent } from "react"
import { Link, useParams, useSearchParams } from "react-router-dom"
import {
  errorMessage,
  literatureOriginalUrl,
  listProjectLiterature,
  type Literature,
  type Paged,
} from "../api"
import { MetadataFields } from "../MetadataFields"
import { PageNav } from "../PageNav"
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
  const page = readPage(searchParams)
  const [name, setName] = useState(applied.name)
  const [rows, setRows] = useState<MetadataCondition[]>(() => conditionRows(applied))
  const [hasKeys, setHasKeys] = useState(applied.hasKeys)
  const [paged, setPaged] = useState<Paged<Literature> | null>(null)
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
      setPaged(null)
      setError("")
      return
    }
    setFormError("")
    parsed.params.set("page", String(readPage(params)))
    let cancelled = false
    listProjectLiterature(projectId, parsed.params)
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
  }, [projectId, queryString])

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const parsed = validatedSearch({ name, conditions: rows, hasKeys })
    if (!parsed.ok) {
      setFormError(parsed.message)
      setPaged(null)
      setError("")
      return
    }
    setFormError("")
    // 提交检索总是回到第一页：parsed.params 不带 page，URL 里的 page 就此清掉。
    if (parsed.params.toString() === queryString) {
      setError("")
      listProjectLiterature(projectId, parsed.params)
        .then(setPaged)
        .catch((caught: unknown) => {
          setPaged(null)
          setError(errorMessage(caught))
        })
      return
    }
    setSearchParams(parsed.params)
  }

  function goPage(next: number) {
    const params = new URLSearchParams(queryString)
    params.set("page", String(next))
    setSearchParams(params)
  }

  const constrained = searchHasConstraint(applied) && formError === ""
  const items = paged?.items ?? null
  const showNoLiterature = paged !== null && paged.total === 0 && !constrained
  const showNoMatch = paged !== null && paged.total === 0 && constrained
  const showEmptyPage = paged !== null && paged.items.length === 0 && paged.total > 0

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
      {paged === null && error === "" && formError === "" ? (
        <p className="lead">正在读取文献。</p>
      ) : null}
      {showNoLiterature ? (
        <p className="lead">这个项目还没有原始文献，点「导入」导入第一篇。</p>
      ) : null}
      {showNoMatch ? <p className="lead">没有符合检索的文献。</p> : null}
      {showEmptyPage ? <p className="lead">这一页是空的，往前翻一页。</p> : null}
      {items && items.length > 0 ? (
        <div className="table-card">
          <table>
            <thead>
              <tr>
                <th scope="col">文献</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((literature) => (
                <tr key={literature.id}>
                  <td>{literature.name}</td>
                  <td>
                    <div className="actions">
                      <Link
                        className="btn"
                        to={literaturePath(`${listPath}/${literature.id}`, searchParams)}
                      >
                        详情
                      </Link>
                      <a
                        className="btn"
                        href={literatureOriginalUrl(projectId, literature.id)}
                      >
                        下载原件
                      </a>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {paged !== null && paged.total > 0 ? (
        <PageNav
          page={page}
          pageSize={paged.page_size}
          total={paged.total}
          onPage={goPage}
        />
      ) : null}
    </>
  )
}

function readPage(params: URLSearchParams): number {
  const value = Number(params.get("page"))
  return Number.isInteger(value) && value >= 1 ? value : 1
}
