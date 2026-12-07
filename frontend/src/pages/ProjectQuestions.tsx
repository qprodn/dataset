import { useCallback, useEffect, useRef, useState, type FormEvent } from "react"
import { Link, useParams, useSearchParams } from "react-router-dom"
import {
  createQuestion,
  deleteQuestion,
  errorMessage,
  listProjectChunks,
  listQuestions,
  updateQuestion,
  type Chunk,
  type Literature,
  type Paged,
  type Question,
} from "../api"
import { PageNav } from "../PageNav"
import { SheetDialog } from "../SheetDialog"
import { listAllProjectLiterature } from "../projectData"

const PAGE_SIZE = 20

export function ProjectQuestions() {
  const { projectId = "" } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const queryString = searchParams.toString()
  const page = readPage(searchParams)
  const appliedLiteratureId = searchParams.get("literature_id") ?? ""
  const appliedChunkId = searchParams.get("chunk_id") ?? ""
  const appliedQ = searchParams.get("q") ?? ""

  const [literatures, setLiteratures] = useState<Literature[] | null>(null)
  const [literatureError, setLiteratureError] = useState("")
  const [paged, setPaged] = useState<Paged<Question> | null>(null)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")

  const [draftLiterature, setDraftLiterature] = useState(appliedLiteratureId)
  const [draftChunk, setDraftChunk] = useState(appliedChunkId)
  const [draftQ, setDraftQ] = useState(appliedQ)
  const [chunks, setChunks] = useState<Chunk[] | null>(null)
  const [chunksError, setChunksError] = useState("")

  const [editing, setEditing] = useState<Question | null>(null)
  const [adding, setAdding] = useState(false)
  const [deleting, setDeleting] = useState<Question | null>(null)
  const latestRequest = useRef(0)

  useEffect(() => {
    let cancelled = false
    setLiteratureError("")
    listAllProjectLiterature(projectId)
      .then((found) => {
        if (!cancelled) setLiteratures(found)
      })
      .catch((caught: unknown) => {
        if (!cancelled) setLiteratureError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId])

  // 地址里的筛选变了就回填表单；提交前的草稿改动不受影响。
  useEffect(() => {
    setDraftLiterature(appliedLiteratureId)
    setDraftChunk(appliedChunkId)
    setDraftQ(appliedQ)
  }, [appliedLiteratureId, appliedChunkId, appliedQ])

  // 文本块下拉跟着草稿里的文献走；没选文献时不给块选项，避免一次列出整个项目。
  useEffect(() => {
    if (draftLiterature === "") {
      setChunks(null)
      setChunksError("")
      return
    }
    let cancelled = false
    setChunks(null)
    setChunksError("")
    listProjectChunks(projectId, draftLiterature)
      .then((found) => {
        if (!cancelled) setChunks(found)
      })
      .catch((caught: unknown) => {
        if (!cancelled) setChunksError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId, draftLiterature])

  const fetchPage = useCallback(
    (params: URLSearchParams) => {
      const requestId = (latestRequest.current += 1)
      listQuestions(projectId, params)
        .then((result) => {
          if (requestId !== latestRequest.current) return
          setPaged(result)
          setError("")
        })
        .catch((caught: unknown) => {
          if (requestId !== latestRequest.current) return
          setPaged(null)
          setError(errorMessage(caught))
        })
    },
    [projectId],
  )

  useEffect(() => {
    const params = new URLSearchParams(queryString)
    params.set("page", String(readPage(params)))
    params.set("page_size", String(PAGE_SIZE))
    fetchPage(params)
  }, [queryString, fetchPage])

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const params = new URLSearchParams()
    if (draftLiterature !== "") params.set("literature_id", draftLiterature)
    if (draftChunk !== "") params.set("chunk_id", draftChunk)
    const keyword = draftQ.trim()
    if (keyword !== "") params.set("q", keyword)
    setSearchParams(params)
  }

  function goPage(next: number) {
    const params = new URLSearchParams(queryString)
    params.set("page", String(next))
    setSearchParams(params)
  }

  function reread() {
    const params = new URLSearchParams(queryString)
    params.set("page", String(page))
    params.set("page_size", String(PAGE_SIZE))
    fetchPage(params)
  }

  function deleted() {
    setDeleting(null)
    setNotice("已删除这条问题。")
    if (paged?.items.length === 1 && page > 1) goPage(page - 1)
    else reread()
  }

  function changed(message: string) {
    setEditing(null)
    setAdding(false)
    setNotice(message)
    reread()
  }

  const hasFilter =
    appliedLiteratureId !== "" || appliedChunkId !== "" || appliedQ.trim() !== ""
  const showNoQuestions = paged !== null && paged.total === 0 && !hasFilter
  const showNoMatch = paged !== null && paged.total === 0 && hasFilter
  const showEmptyPage = paged !== null && paged.items.length === 0 && paged.total > 0

  return (
    <>
      <div className="page-head">
        <div>
          <h1>问题</h1>
          <p className="lead">
            这个项目里的全部问题，按生成顺序排列。可以按文献、文本块和关键词筛，也可以手写和改文本。
          </p>
        </div>
        <div className="actions">
          <button
            className="btn primary"
            type="button"
            disabled={literatures === null}
            onClick={() => setAdding(true)}
          >
            新增问题
          </button>
        </div>
      </div>

      <form className="search" onSubmit={onSubmit}>
        <label>
          文献
          <select
            value={draftLiterature}
            onChange={(event) => {
              setDraftLiterature(event.target.value)
              setDraftChunk("")
            }}
          >
            <option value="">全部文献</option>
            {literatures === null ? (
              <option value="" disabled>
                正在读取文献…
              </option>
            ) : (
              literatures.map((literature) => (
                <option key={literature.id} value={literature.id}>
                  {literature.name}
                </option>
              ))
            )}
          </select>
        </label>
        <label>
          文本块
          <select
            value={draftChunk}
            disabled={draftLiterature === "" || chunks === null}
            onChange={(event) => setDraftChunk(event.target.value)}
          >
            <option value="">
              {draftLiterature === ""
                ? "先选文献"
                : chunks === null
                  ? "正在读取文本块…"
                  : "全部文本块"}
            </option>
            {(chunks ?? []).map((chunk) => (
              <option key={chunk.id} value={chunk.id}>
                {previewText(chunk.content, 48)}
              </option>
            ))}
          </select>
        </label>
        <label>
          问题文本关键词
          <input
            type="text"
            value={draftQ}
            onChange={(event) => setDraftQ(event.target.value)}
          />
        </label>
        <div className="btn-row">
          <button className="btn primary" type="submit">
            筛选
          </button>
          <Link className="btn" to={`/projects/${projectId}/questions`}>
            清除
          </Link>
        </div>
        {literatureError ? <p className="miss">{literatureError}</p> : null}
        {chunksError ? <p className="miss">{chunksError}</p> : null}
      </form>

      {error ? <p className="miss">{error}</p> : null}
      {notice ? <p className="hint">{notice}</p> : null}
      {paged === null && error === "" ? <p className="lead">正在读取问题。</p> : null}
      {showNoQuestions ? (
        <p className="lead">这个项目还没有问题。可以点「新增问题」手写，或到文本块页生成。</p>
      ) : null}
      {showNoMatch ? <p className="lead">没有符合筛选的问题。</p> : null}
      {showEmptyPage ? <p className="lead">这一页是空的，往前翻一页。</p> : null}

      {paged !== null && paged.items.length > 0 ? (
        <div className="table-card">
          <table className="row-actions">
            <thead>
              <tr>
                <th scope="col">问题</th>
                <th scope="col">来源文献</th>
                <th scope="col">当前文献</th>
                <th scope="col">GA 对</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              {paged.items.map((question) => (
                <tr key={question.id}>
                  <td>{question.text}</td>
                  <td>{question.source_name}</td>
                  <td>
                    {question.literature_name ?? <span className="quiet">已删除</span>}
                  </td>
                  <td>
                    {question.ga_pair === null ? (
                      <span className="quiet">—</span>
                    ) : (
                      `${question.ga_pair.genre_title} / ${question.ga_pair.audience_title}`
                    )}
                  </td>
                  <td>
                    <div className="actions">
                      <button
                        className="btn"
                        type="button"
                        onClick={() => setEditing(question)}
                      >
                        改文本
                      </button>
                      <button
                        className="btn danger"
                        type="button"
                        onClick={() => setDeleting(question)}
                      >
                        删除
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {paged !== null && paged.total > 0 ? (
        <PageNav page={page} pageSize={paged.page_size} total={paged.total} onPage={goPage} />
      ) : null}

      {adding && literatures !== null ? (
        <AddQuestionDialog
          projectId={projectId}
          literatures={literatures}
          onClose={() => setAdding(false)}
          onAdded={() => changed("已新增问题。")}
        />
      ) : null}

      {editing !== null ? (
        <EditQuestionDialog
          projectId={projectId}
          question={editing}
          onClose={() => setEditing(null)}
          onSaved={() => changed("已保存问题文本。")}
        />
      ) : null}

      {deleting !== null ? (
        <DeleteQuestionDialog
          projectId={projectId}
          question={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={deleted}
        />
      ) : null}
    </>
  )
}

type AddQuestionDialogProps = {
  projectId: string
  literatures: Literature[]
  onClose: () => void
  onAdded: () => void
}

function AddQuestionDialog({
  projectId,
  literatures,
  onClose,
  onAdded,
}: AddQuestionDialogProps) {
  const [literatureId, setLiteratureId] = useState(literatures[0]?.id ?? "")
  const [chunks, setChunks] = useState<Chunk[] | null>(null)
  const [chunkId, setChunkId] = useState("")
  const [chunkError, setChunkError] = useState("")
  const [text, setText] = useState("")
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")

  useEffect(() => {
    if (literatureId === "") {
      setChunks([])
      return
    }
    let cancelled = false
    setChunks(null)
    setChunkId("")
    setChunkError("")
    listProjectChunks(projectId, literatureId)
      .then((found) => {
        if (cancelled) return
        setChunks(found)
        setChunkId(found[0]?.id ?? "")
      })
      .catch((caught: unknown) => {
        if (!cancelled) setChunkError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId, literatureId])

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (chunkId === "") {
      setError("先选一块文本块")
      return
    }
    if (text.trim() === "") {
      setError("问题文本必填")
      return
    }
    setPending(true)
    setError("")
    try {
      await createQuestion(projectId, chunkId, text)
      onAdded()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <SheetDialog
      title="新增问题"
      onClose={onClose}
      busy={pending}
      footer={
        <>
          <button className="btn" type="button" disabled={pending} onClick={onClose}>
            取消
          </button>
          <button
            className="btn primary"
            type="submit"
            form="add-question-form"
            disabled={pending || literatures.length === 0}
          >
            保存
          </button>
        </>
      }
    >
      {literatures.length === 0 ? (
        <p className="lead">这个项目还没有文献，先导入文献并上传文本块。</p>
      ) : (
        <form id="add-question-form" onSubmit={onSubmit}>
          <label>
            文献
            <select
              value={literatureId}
              disabled={pending}
              onChange={(event) => setLiteratureId(event.target.value)}
            >
              {literatures.map((literature) => (
                <option key={literature.id} value={literature.id}>
                  {literature.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            文本块
            <select
              value={chunkId}
              disabled={pending || chunks === null}
              onChange={(event) => setChunkId(event.target.value)}
            >
              {chunks === null ? (
                <option value="">正在读取文本块…</option>
              ) : chunks.length === 0 ? (
                <option value="">这篇文献还没有文本块</option>
              ) : (
                chunks.map((chunk) => (
                  <option key={chunk.id} value={chunk.id}>
                    {previewText(chunk.content, 64)}
                  </option>
                ))
              )}
            </select>
          </label>
          <label>
            问题文本
            <textarea
              rows={4}
              value={text}
              required
              autoFocus
              disabled={pending}
              onChange={(event) => setText(event.target.value)}
            />
          </label>
          <p className="hint">
            手写的问题没有 GA 归属，<code>ga_pair_id</code> 为空；不会自动去重。
          </p>
          {chunkError ? <p className="miss">{chunkError}</p> : null}
          {error ? <p className="miss">{error}</p> : null}
        </form>
      )}
    </SheetDialog>
  )
}

type EditQuestionDialogProps = {
  projectId: string
  question: Question
  onClose: () => void
  onSaved: () => void
}

function EditQuestionDialog({
  projectId,
  question,
  onClose,
  onSaved,
}: EditQuestionDialogProps) {
  const [text, setText] = useState(question.text)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (text.trim() === "") {
      setError("问题文本必填")
      return
    }
    setPending(true)
    setError("")
    try {
      await updateQuestion(projectId, question.id, text)
      onSaved()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <SheetDialog
      title="改问题文本"
      onClose={onClose}
      busy={pending}
      footer={
        <>
          <button className="btn" type="button" disabled={pending} onClick={onClose}>
            取消
          </button>
          <button
            className="btn primary"
            type="submit"
            form="edit-question-form"
            disabled={pending}
          >
            保存
          </button>
        </>
      }
    >
      <p className="hint">只改文本，GA 归属不变。来源：{question.source_name}</p>
      <form id="edit-question-form" onSubmit={onSubmit}>
        <label>
          问题文本
          <textarea
            rows={4}
            value={text}
            required
            autoFocus
            disabled={pending}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        {error ? <p className="miss">{error}</p> : null}
      </form>
    </SheetDialog>
  )
}

type DeleteQuestionDialogProps = {
  projectId: string
  question: Question
  onClose: () => void
  onDeleted: () => void
}

function DeleteQuestionDialog({
  projectId,
  question,
  onClose,
  onDeleted,
}: DeleteQuestionDialogProps) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")

  async function remove() {
    setPending(true)
    setError("")
    try {
      await deleteQuestion(projectId, question.id)
      onDeleted()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <SheetDialog
      title="删除这条问题"
      onClose={onClose}
      busy={pending}
      danger
      footer={
        <>
          <button className="btn" type="button" disabled={pending} onClick={onClose}>
            取消
          </button>
          <button
            className="btn danger primary"
            type="button"
            disabled={pending}
            onClick={() => void remove()}
          >
            删除
          </button>
        </>
      }
    >
      <p className="lead">{question.text}</p>
      <p className="hint">删除后不能撤销。来源：{question.source_name}</p>
      {error ? <p className="miss">{error}</p> : null}
    </SheetDialog>
  )
}

function previewText(text: string, max: number): string {
  const flat = text.replace(/\s+/g, " ").trim()
  return flat.length > max ? `${flat.slice(0, max)}…` : flat
}

function readPage(params: URLSearchParams): number {
  const value = Number(params.get("page"))
  return Number.isInteger(value) && value >= 1 ? value : 1
}
