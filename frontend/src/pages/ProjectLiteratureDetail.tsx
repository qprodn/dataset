import { useEffect, useState, type FormEvent } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"
import {
  ApiError,
  deleteProjectLiterature,
  errorMessage,
  getProjectLiterature,
  listProjectChunks,
  literatureOriginalUrl,
  updateProjectLiterature,
  type Chunk,
  type Literature,
} from "../api"
import { MetadataFields } from "../MetadataFields"
import { downloadText, safeFileName } from "../download"
import { literaturePath } from "../literatureSearch"
import { formatMetadata, metadataFromRows, rowsFromMetadata, type MetaRow } from "../metadata"

export function ProjectLiteratureDetail() {
  const { projectId = "", literatureId = "" } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const listTo = literaturePath(`/projects/${projectId}/literature`, searchParams)
  const [literature, setLiterature] = useState<Literature | null>(null)
  const [chunks, setChunks] = useState<Chunk[] | null>(null)
  const [chunksError, setChunksError] = useState("")
  const [missing, setMissing] = useState(false)
  const [name, setName] = useState("")
  const [rows, setRows] = useState<MetaRow[]>([{ key: "", value: "" }])
  const [error, setError] = useState("")
  const [pending, setPending] = useState(false)
  const [confirming, setConfirming] = useState(false)

  useEffect(() => {
    let cancelled = false
    setChunks(null)
    setChunksError("")
    getProjectLiterature(projectId, literatureId)
      .then((found) => {
        if (cancelled) return
        setLiterature(found)
        setName(found.name)
        setRows(rowsFromMetadata(found.metadata))
      })
      .catch((caught: unknown) => {
        if (cancelled) return
        if (caught instanceof ApiError && caught.status === 404) {
          setMissing(true)
          return
        }
        setError(errorMessage(caught))
      })
    listProjectChunks(projectId, literatureId)
      .then((found) => {
        if (!cancelled) setChunks(found)
      })
      .catch((caught: unknown) => {
        if (!cancelled) setChunksError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId, literatureId])

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (name.trim() === "") {
      setError("文献名称必填")
      return
    }
    const parsed = metadataFromRows(rows)
    if (!parsed.ok) {
      setError(parsed.message)
      return
    }
    setPending(true)
    setError("")
    try {
      const updated = await updateProjectLiterature(projectId, literatureId, name, parsed.metadata)
      setLiterature(updated)
      setName(updated.name)
      setRows(rowsFromMetadata(updated.metadata))
      setPending(false)
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  async function remove() {
    setPending(true)
    setError("")
    try {
      await deleteProjectLiterature(projectId, literatureId, false)
      navigate(listTo)
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  if (missing) {
    return (
      <>
        <h1>这篇文献不存在</h1>
        <p className="lead">
          <Link to={listTo}>返回文献</Link>
        </p>
      </>
    )
  }

  if (!literature) {
    return error ? <p className="miss">{error}</p> : <p className="lead">正在读取这篇文献。</p>
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{literature.name}</h1>
          <p className="lead">
            导入 {formatTime(literature.created_at)} · 更新 {formatTime(literature.updated_at)}
          </p>
        </div>
        <div className="actions">
          <Link className="btn" to={listTo}>
            返回文献
          </Link>
          <a className="btn" href={literatureOriginalUrl(projectId, literatureId)}>
            下载原件
          </a>
          <button className="btn danger" type="button" onClick={() => setConfirming(true)}>
            删除
          </button>
        </div>
      </div>
      <form className="sheet" onSubmit={onSubmit}>
        <label>
          文献名称
          <input type="text" value={name} required onChange={(event) => setName(event.target.value)} />
        </label>
        <MetadataFields rows={rows} onChange={setRows} />
        {error && !confirming ? <p className="miss">{error}</p> : null}
        <div className="btn-row end">
          <button className="btn primary" type="submit" disabled={pending}>
            保存
          </button>
        </div>
      </form>
      {confirming ? (
        <section className="sheet danger">
          <h1>
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
              <path
                fill="currentColor"
                fillRule="evenodd"
                d="M8 1.25a6.75 6.75 0 1 0 .001 13.5A6.75 6.75 0 0 0 8 1.25zm0 2.85a.75.75 0 0 1 .75.75v3.3a.75.75 0 0 1-1.5 0v-3.3a.75.75 0 0 1 .75-.75zM8 10.25a.85.85 0 1 1 0 1.7.85.85 0 0 1 0-1.7z"
              />
            </svg>
            删除《{literature.name}》
          </h1>
          <p className="lead">
            将删掉这篇原始文献、它的文献 metadata 和它的原件。删掉之后不能撤销。
          </p>
          {error ? <p className="miss">{error}</p> : null}
          <div className="btn-row">
            <button className="btn" type="button" onClick={() => setConfirming(false)}>
              取消
            </button>
            <button className="btn danger primary" type="button" disabled={pending} onClick={remove}>
              删除
            </button>
          </div>
        </section>
      ) : null}
      <section className="chunks">
        <div className="group-head">
          <h2>文本块</h2>
          {chunks !== null ? <span className="lead">共 {chunks.length} 块</span> : null}
        </div>
        {chunksError ? <p className="miss">{chunksError}</p> : null}
        {chunks === null && chunksError === "" ? <p className="lead">正在读取文本块。</p> : null}
        {chunks !== null && chunks.length === 0 ? (
          <p className="lead">这篇文献还没有文本块。</p>
        ) : null}
        {chunks !== null && chunks.length > 0 ? (
          <div className="table-card">
            <table>
              <thead>
                <tr>
                  <th scope="col">正文</th>
                  <th scope="col">文本块 metadata</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {chunks.map((chunk) => (
                  <tr key={chunk.id}>
                    <td className="chunk-preview">{chunk.content}</td>
                    <td>{formatMetadata(chunk.metadata)}</td>
                    <td>
                      <button
                        className="btn"
                        type="button"
                        onClick={() =>
                          downloadText(
                            `${safeFileName(chunk.source_name)}-${chunk.id}.txt`,
                            chunk.content,
                          )
                        }
                      >
                        下载
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>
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
