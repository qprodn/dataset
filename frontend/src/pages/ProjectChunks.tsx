import { useCallback, useEffect, useRef, useState } from "react"
import { Link, useParams, useSearchParams } from "react-router-dom"
import {
  errorMessage,
  generateQuestions,
  listGaPairs,
  listProjectChunksPaged,
  type Literature,
  type Paged,
  type ProjectChunk,
} from "../api"
import { PageNav } from "../PageNav"
import { SheetDialog } from "../SheetDialog"
import { listAllProjectLiterature } from "../projectData"

type BatchStatus = "waiting" | "running" | "ok" | "failed"

type BatchItem = {
  id: string
  label: string
  status: BatchStatus
  message: string
}

type BatchState = {
  phase: "running" | "done"
  total: number
  done: number
  items: BatchItem[]
  summary: string
}

type GenerationTarget = {
  mode: "single" | "batch"
  chunks: ProjectChunk[]
}

type ChunkGroup = {
  key: string
  name: string
  deleted: boolean
  chunks: ProjectChunk[]
}

export function ProjectChunks() {
  const { projectId = "" } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const queryString = searchParams.toString()
  const page = readPage(searchParams)
  const literatureId = searchParams.get("literature_id") ?? ""
  const onlyWithoutQuestions = searchParams.get("has_questions") === "false"

  const [literatures, setLiteratures] = useState<Literature[] | null>(null)
  const [literatureError, setLiteratureError] = useState("")
  const [paged, setPaged] = useState<Paged<ProjectChunk> | null>(null)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [selected, setSelected] = useState<Set<string>>(() => new Set())
  const [target, setTarget] = useState<GenerationTarget | null>(null)
  const [batch, setBatch] = useState<BatchState | null>(null)
  const latestRequest = useRef(0)
  const batchRun = useRef<{ cancelled: boolean } | null>(null)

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

  // 关页面就停：还在排队的块不再发请求，已经落库成功的保留。
  useEffect(() => {
    return () => {
      if (batchRun.current !== null) batchRun.current.cancelled = true
    }
  }, [])

  const fetchPage = useCallback(
    (params: URLSearchParams) => {
      const requestId = (latestRequest.current += 1)
      listProjectChunksPaged(projectId, params)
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
    fetchPage(params)
  }, [queryString, fetchPage])

  // 筛选或翻页后不保留上一页的选择，避免批量生成时点到看不见的块。
  useEffect(() => {
    setSelected(new Set())
  }, [queryString])

  function changeLiterature(value: string) {
    const params = new URLSearchParams(queryString)
    if (value === "") params.delete("literature_id")
    else params.set("literature_id", value)
    params.delete("page")
    setSearchParams(params)
  }

  function toggleOnlyWithoutQuestions() {
    const params = new URLSearchParams(queryString)
    if (onlyWithoutQuestions) params.delete("has_questions")
    else params.set("has_questions", "false")
    params.delete("page")
    setSearchParams(params)
  }

  function goPage(next: number) {
    const params = new URLSearchParams(queryString)
    params.set("page", String(next))
    setSearchParams(params)
  }

  const items = paged?.items ?? []
  const groups = groupChunks(items)
  const allSelected = items.length > 0 && items.every((item) => selected.has(item.id))
  const selectedChunks = items.filter((item) => selected.has(item.id))
  const batchRunning = batch !== null && batch.phase !== "done"
  const hasFilter = literatureId !== "" || onlyWithoutQuestions

  function toggleSelected(id: string) {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function toggleAll() {
    setSelected(allSelected ? new Set() : new Set(items.map((item) => item.id)))
  }

  async function startGeneration(count: number | null) {
    if (target === null) return
    if (target.mode === "single") {
      const chunk = target.chunks[0]
      const result = await generateQuestions(projectId, chunk.id, count)
      const failedPairs = result.pairs.filter((pair) => !pair.ok).length
      setPaged((current) =>
        current === null
          ? current
          : {
              ...current,
              items: current.items.map((item) =>
                item.id === chunk.id
                  ? { ...item, question_count: item.question_count + result.created_count }
                  : item,
              ),
            },
      )
      setNotice(
        `已为这一块生成 ${result.created_count} 条问题。${
          failedPairs > 0 ? `另有 ${failedPairs} 对失败，问题的套数可能不全。` : ""
        }`,
      )
      return
    }
    runBatch(target.chunks, count)
  }

  function runBatch(chunks: ProjectChunk[], count: number | null) {
    const run = { cancelled: false }
    batchRun.current = run
    setNotice("")
    setBatch({
      phase: "running",
      total: chunks.length,
      done: 0,
      items: chunks.map((chunk) => ({
        id: chunk.id,
        label: `${chunk.source_name} · ${previewText(chunk.content, 48)}`,
        status: "waiting",
        message: "",
      })),
      summary: "",
    })
    let nextIndex = 0
    let doneCount = 0
    let failedCount = 0

    function mark(id: string, status: BatchStatus, message: string) {
      if (run.cancelled) return
      doneCount += 1
      setBatch((current) =>
        current === null
          ? current
          : {
              ...current,
              done: doneCount,
              items: current.items.map((item) =>
                item.id === id ? { ...item, status, message } : item,
              ),
            },
      )
    }

    async function worker() {
      for (;;) {
        if (run.cancelled) return
        const index = nextIndex
        nextIndex += 1
        if (index >= chunks.length) return
        const chunk = chunks[index]
        setBatch((current) =>
          current === null
            ? current
            : {
                ...current,
                items: current.items.map((item) =>
                  item.id === chunk.id ? { ...item, status: "running" } : item,
                ),
              },
        )
        try {
          const result = await generateQuestions(projectId, chunk.id, count)
          if (run.cancelled) return
          const failedPairs = result.pairs.filter((pair) => !pair.ok).length
          mark(
            chunk.id,
            "ok",
            `创建 ${result.created_count} 题${failedPairs > 0 ? `，${failedPairs} 对失败` : ""}`,
          )
          setPaged((current) =>
            current === null
              ? current
              : {
                  ...current,
                  items: current.items.map((item) =>
                    item.id === chunk.id
                      ? {
                          ...item,
                          question_count: item.question_count + result.created_count,
                        }
                      : item,
                  ),
                },
          )
        } catch (caught) {
          if (run.cancelled) return
          failedCount += 1
          mark(chunk.id, "failed", errorMessage(caught))
        }
      }
    }

    // 固定并发 3；关页面后 run.cancelled 为真，未开始的块不再发请求。
    void Promise.all([worker(), worker(), worker()]).then(() => {
      if (run.cancelled) return
      setBatch((current) =>
        current === null
          ? current
          : {
              ...current,
              phase: "done",
              summary:
                failedCount === 0
                  ? `结束：${chunks.length} 块全部生成成功。`
                  : `结束：成功 ${chunks.length - failedCount} 块，失败 ${failedCount} 块；失败原因见上表。`,
            },
      )
    })
  }

  const showNoChunks = paged !== null && paged.total === 0 && !hasFilter
  const showNoMatch = paged !== null && paged.total === 0 && hasFilter
  const showEmptyPage = paged !== null && paged.items.length === 0 && paged.total > 0

  return (
    <>
      <div className="page-head">
        <div>
          <h1>文本块</h1>
          <p className="lead">
            这个项目里的全部文本块，按文献分组。这里只读；从这里可以直接给块生成问题。
          </p>
        </div>
      </div>
      <form className="search" onSubmit={(event) => event.preventDefault()}>
        <label>
          文献
          <select
            value={literatureId}
            onChange={(event) => changeLiterature(event.target.value)}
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
        <label className="check">
          <input
            type="checkbox"
            checked={onlyWithoutQuestions}
            onChange={toggleOnlyWithoutQuestions}
          />
          只看还没有问题的块
        </label>
        <div className="btn-row">
          <Link className="btn" to={`/projects/${projectId}/chunks`}>
            清除筛选
          </Link>
        </div>
        {literatureError ? <p className="miss">{literatureError}</p> : null}
      </form>

      {batch !== null ? (
        <section className="card">
          <div className="group-head">
            <h2>批量生成</h2>
            {batch.phase === "running" ? (
              <span className="quiet">
                已完成 {batch.done} / 共 {batch.total} 块
              </span>
            ) : (
              <span className="quiet">已完成</span>
            )}
          </div>
          <p className="hint">
            固定同时跑 3 块；离开本页会停止，已经成功落库的问题不受影响。
          </p>
          {batch.phase === "running" ? (
            <div className="progress">
              <span />
            </div>
          ) : null}
          {batch.summary ? <p className="hint">{batch.summary}</p> : null}
          <div className="table-card">
            <table>
              <thead>
                <tr>
                  <th scope="col">文本块</th>
                  <th scope="col">结果</th>
                  <th scope="col">说明</th>
                </tr>
              </thead>
              <tbody>
                {batch.items.map((item) => (
                  <tr key={item.id}>
                    <td>{item.label}</td>
                    <td>
                      {item.status === "waiting" ? (
                        <span className="quiet">等待</span>
                      ) : item.status === "running" ? (
                        <span className="quiet">生成中…</span>
                      ) : item.status === "ok" ? (
                        <span className="chip">成功</span>
                      ) : (
                        <span className="miss">失败</span>
                      )}
                    </td>
                    <td>
                      {item.status === "failed" ? (
                        <span className="miss">{item.message}</span>
                      ) : (
                        item.message
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {error ? <p className="miss">{error}</p> : null}
      {notice ? <p className="hint">{notice}</p> : null}
      {paged === null && error === "" ? <p className="lead">正在读取文本块。</p> : null}
      {showNoChunks ? (
        <p className="lead">这个项目还没有文本块。文本块由外部程序切好后整批上传到文献。</p>
      ) : null}
      {showNoMatch ? <p className="lead">没有符合条件的文本块。</p> : null}
      {showEmptyPage ? <p className="lead">这一页是空的，往前翻一页。</p> : null}

      {items.length > 0 ? (
        <div className="toolbar">
          <label className="check">
            <input type="checkbox" checked={allSelected} onChange={toggleAll} />
            全选当前页
          </label>
          <span className="quiet">已选 {selectedChunks.length} 块</span>
          <button
            className="btn primary"
            type="button"
            disabled={selectedChunks.length === 0 || batchRunning}
            onClick={() => setTarget({ mode: "batch", chunks: selectedChunks })}
          >
            批量生成（{selectedChunks.length}）
          </button>
        </div>
      ) : null}

      {groups.map((group) => (
        <section className="card" key={group.key}>
          <div className="group-head">
            <h2>
              {group.name}
              {group.deleted ? (
                <>
                  {" "}
                  <span className="chip">原始文献已删除</span>
                </>
              ) : null}
            </h2>
            <span className="quiet">{group.chunks.length} 块</span>
          </div>
          {group.deleted ? (
            <p className="hint">这篇文献已经删除，块按上传时的来源名称归组。</p>
          ) : null}
          <div className="table-card">
            <table>
              <thead>
                <tr>
                  <th scope="col">
                    <span className="quiet">选择</span>
                  </th>
                  <th scope="col">正文预览</th>
                  <th scope="col">问题数</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {group.chunks.map((chunk) => (
                  <tr key={chunk.id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label="选择这块文本块"
                        checked={selected.has(chunk.id)}
                        onChange={() => toggleSelected(chunk.id)}
                      />
                    </td>
                    <td className="chunk-preview">{previewText(chunk.content, 200)}</td>
                    <td>{chunk.question_count}</td>
                    <td>
                      <button
                        className="btn"
                        type="button"
                        disabled={batchRunning}
                        onClick={() => setTarget({ mode: "single", chunks: [chunk] })}
                      >
                        生成问题
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}

      {paged !== null && paged.total > 0 ? (
        <PageNav page={page} pageSize={paged.page_size} total={paged.total} onPage={goPage} />
      ) : null}

      {target !== null ? (
        <GenerateQuestionsDialog
          projectId={projectId}
          chunks={target.chunks}
          onClose={() => setTarget(null)}
          onStart={startGeneration}
        />
      ) : null}
    </>
  )
}

type GenerateQuestionsDialogProps = {
  projectId: string
  chunks: ProjectChunk[]
  onClose: () => void
  onStart: (count: number | null) => Promise<void>
}

function GenerateQuestionsDialog({
  projectId,
  chunks,
  onClose,
  onStart,
}: GenerateQuestionsDialogProps) {
  const [countText, setCountText] = useState("")
  const [pairCounts, setPairCounts] = useState<Record<string, number> | null>(null)
  const [pairError, setPairError] = useState("")
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")

  useEffect(() => {
    let cancelled = false
    const ids = Array.from(
      new Set(
        chunks
          .filter((chunk) => chunk.literature_name !== null)
          .map((chunk) => chunk.literature_id),
      ),
    )
    Promise.all(
      ids.map(async (id) => {
        const pairs = await listGaPairs(projectId, id)
        return [id, pairs.filter((pair) => pair.is_active).length] as const
      }),
    )
      .then((entries) => {
        if (!cancelled) setPairCounts(Object.fromEntries(entries))
      })
      .catch((caught: unknown) => {
        if (cancelled) return
        setPairCounts({})
        setPairError(errorMessage(caught))
      })
    return () => {
      cancelled = true
    }
  }, [projectId, chunks])

  const trimmed = countText.trim()
  let explicitCount: number | null = null
  let countError = ""
  if (trimmed !== "") {
    const parsed = Number(trimmed)
    if (!Number.isInteger(parsed) || parsed < 1 || parsed > 50) {
      countError = "每套题数要填 1 到 50 的整数，或留空按字数自动算。"
    } else {
      explicitCount = parsed
    }
  }

  const estimate = chunks.reduce((sum, chunk) => {
    const perChunk = explicitCount ?? defaultQuestionCount(chunk.content)
    const active = pairCounts?.[chunk.literature_id] ?? 0
    const multiplier = chunk.literature_name === null ? 1 : Math.max(1, active)
    return sum + perChunk * multiplier
  }, 0)
  const loadingPairs = pairCounts === null && pairError === ""
  const literatureCount = new Set(chunks.map((chunk) => chunk.literature_id)).size

  async function start() {
    if (countError !== "" || loadingPairs) return
    setPending(true)
    setError("")
    try {
      await onStart(explicitCount)
      onClose()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <SheetDialog
      title={chunks.length === 1 ? "生成问题" : `批量生成问题（${chunks.length} 块）`}
      onClose={onClose}
      busy={pending}
      footer={
        <>
          <button
            className="btn"
            type="button"
            disabled={pending}
            onClick={onClose}
          >
            取消
          </button>
          <button
            className="btn primary"
            type="button"
            disabled={pending || countError !== "" || loadingPairs}
            onClick={() => void start()}
          >
            {pending ? "生成中…" : "开始生成"}
          </button>
        </>
      }
    >
      {chunks.length === 1 ? (
        <p className="lead">
          {chunks[0].source_name}：{previewText(chunks[0].content, 160)}
        </p>
      ) : (
        <p className="hint">
          已选 {chunks.length} 块，涉及 {literatureCount} 篇文献。每块独立生成，一块失败不影响其他块。
        </p>
      )}
      <label>
        每块每套题数（可留空）
        <input
          type="number"
          min={1}
          max={50}
          step={1}
          value={countText}
          placeholder="留空按正文长度自动算（1–50）"
          disabled={pending}
          onChange={(event) => setCountText(event.target.value)}
        />
      </label>
      <p className="hint">
        预计总数 = 每块题数 × 该文献启用对数（没有启用对时按 1 套）。
        {loadingPairs ? " 正在读取 GA 对…" : ` 预计约 ${estimate} 题。`}
      </p>
      {pairError ? (
        <p className="miss">
          读取 GA 对失败：{pairError}。预计总数只按每块一套算，生成时仍按服务端的启用对执行。
        </p>
      ) : null}
      {!loadingPairs && countError === "" && estimate > 100 ? (
        <div className="callout stale">
          <strong>预计总数 {estimate} 题</strong>
          <p>超过 100 题，可能耗时较长；可以继续。</p>
        </div>
      ) : null}
      {countError ? <p className="miss">{countError}</p> : null}
      {error ? <p className="miss">{error}</p> : null}
    </SheetDialog>
  )
}

function groupChunks(items: ProjectChunk[]): ChunkGroup[] {
  const groups: ChunkGroup[] = []
  const byKey = new Map<string, ChunkGroup>()
  for (const chunk of items) {
    const deleted = chunk.literature_name === null
    const key = deleted
      ? `deleted:${chunk.source_name}`
      : `literature:${chunk.literature_id}`
    let group = byKey.get(key)
    if (group === undefined) {
      group = {
        key,
        name: chunk.literature_name ?? chunk.source_name,
        deleted,
        chunks: [],
      }
      byKey.set(key, group)
      groups.push(group)
    }
    group.chunks.push(chunk)
  }
  return groups
}

/** 和服务端默认题数一致：max(1, ceil(字数 / 240))，再夹在 1 到 50。 */
function defaultQuestionCount(content: string): number {
  return Math.min(50, Math.max(1, Math.ceil(content.length / 240)))
}

function previewText(text: string, max: number): string {
  const flat = text.replace(/\s+/g, " ").trim()
  return flat.length > max ? `${flat.slice(0, max)}…` : flat
}

function readPage(params: URLSearchParams): number {
  const value = Number(params.get("page"))
  return Number.isInteger(value) && value >= 1 ? value : 1
}
