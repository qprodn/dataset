import { useState, type DragEvent, type FormEvent } from "react"
import { Link, useNavigate, useParams } from "react-router-dom"
import { errorMessage, importLiterature } from "../api"
import { MetadataFields } from "../MetadataFields"
import { acceptedOriginal, metadataFromRows, type MetaRow } from "../metadata"

export function ProjectImport() {
  const { projectId = "" } = useParams()
  const navigate = useNavigate()
  const [name, setName] = useState("")
  const [rows, setRows] = useState<MetaRow[]>([{ key: "", value: "" }])
  const [original, setOriginal] = useState<File | null>(null)
  const [error, setError] = useState("")
  const [pending, setPending] = useState(false)
  const literaturePath = `/projects/${projectId}/literature`

  function choose(file: File | null) {
    setOriginal(file)
    if (file && !acceptedOriginal(file.name)) {
      setError("只接受 pdf、doc、docx、txt、md、json、jsonl")
      return
    }
    setError("")
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    choose(event.dataTransfer.files.item(0))
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (name.trim() === "") {
      setError("文献名称必填")
      return
    }
    if (!original) {
      setError("先选择一份原件")
      return
    }
    if (!acceptedOriginal(original.name)) {
      setError("只接受 pdf、doc、docx、txt、md、json、jsonl")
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
      await importLiterature(projectId, name, parsed.metadata, original)
      navigate(literaturePath)
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>导入</h1>
          <p className="lead">把一份文件存成这个项目的原始文献。填写文献名称和文献 metadata。</p>
        </div>
        <Link className="btn" to={literaturePath}>
          返回文献
        </Link>
      </div>
      <form className="sheet ingest" onSubmit={onSubmit}>
        <div
          className="drop"
          onDragOver={(event) => event.preventDefault()}
          onDrop={onDrop}
        >
          <p>把 pdf、doc、docx、txt、md、json、jsonl 拖到这里</p>
          <div>
            <span>{original ? original.name : "还没有选择原件"}</span>
            <label className="btn">
              选择
              <input
                type="file"
                accept=".pdf,.doc,.docx,.txt,.md,.json,.jsonl"
                hidden
                onChange={(event) => choose(event.target.files?.item(0) ?? null)}
              />
            </label>
          </div>
          <p className="hint">文献名称和文献 metadata 由人填写。</p>
        </div>
        <label>
          文献名称
          <input type="text" value={name} required onChange={(event) => setName(event.target.value)} />
        </label>
        <MetadataFields rows={rows} onChange={setRows} />
        {error ? <p className="miss">{error}</p> : null}
        <div className="btn-row end">
          <Link className="btn" to={literaturePath}>
            取消
          </Link>
          <button className="btn primary" type="submit" disabled={pending}>
            导入
          </button>
        </div>
      </form>
    </>
  )
}
