import { useEffect, useState, type FormEvent } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom"
import {
  deleteLiterature,
  errorMessage,
  getLiterature,
  LiteratureError,
  updateLiterature,
  type Literature,
} from "../api"
import { MetadataFields } from "../MetadataFields"
import { literaturePath } from "../literatureSearch"
import { metadataFromRows, rowsFromMetadata, type MetaRow } from "../metadata"

export function Detail() {
  const { id = "" } = useParams()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const libraryTo = literaturePath("/literature", searchParams)
  const [literature, setLiterature] = useState<Literature | null>(null)
  const [missing, setMissing] = useState(false)
  const [name, setName] = useState("")
  const [rows, setRows] = useState<MetaRow[]>([{ key: "", value: "" }])
  const [error, setError] = useState("")
  const [pending, setPending] = useState(false)
  const [confirming, setConfirming] = useState(false)

  useEffect(() => {
    let cancelled = false
    getLiterature(id)
      .then((found) => {
        if (cancelled) return
        setLiterature(found)
        setName(found.name)
        setRows(rowsFromMetadata(found.metadata))
      })
      .catch((caught: unknown) => {
        if (cancelled) return
        if (caught instanceof LiteratureError && caught.status === 404) {
          setMissing(true)
          return
        }
        setError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [id])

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
      const updated = await updateLiterature(id, name, parsed.metadata)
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
      await deleteLiterature(id)
      navigate(libraryTo)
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
          <Link to={libraryTo}>返回文献库</Link>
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
            入库 {formatTime(literature.created_at)} · 更新 {formatTime(literature.updated_at)}
          </p>
        </div>
        <Link className="btn" to={libraryTo}>
          返回文献库
        </Link>
      </div>
      <form className="sheet" onSubmit={onSubmit}>
        <label>
          文献名称
          <input type="text" value={name} required onChange={(event) => setName(event.target.value)} />
        </label>
        <MetadataFields rows={rows} onChange={setRows} />
        {error ? <p className="miss">{error}</p> : null}
        <div className="btn-row end">
          <button className="btn primary" type="submit" disabled={pending}>
            保存
          </button>
          <button className="btn danger" type="button" onClick={() => setConfirming(true)}>
            删除
          </button>
        </div>
      </form>
      {confirming ? (
        <section className="sheet danger">
          <h1>删除这篇文献</h1>
          <p className="lead">原件会一并删除。</p>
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
