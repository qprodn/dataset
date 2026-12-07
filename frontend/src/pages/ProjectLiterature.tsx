import { useCallback, useEffect, useRef, useState, type FormEvent } from "react"
import { Link, useParams, useSearchParams } from "react-router-dom"
import {
  errorMessage,
  generateGaPairs,
  literatureOriginalUrl,
  listProjectLiterature,
  type Literature,
  type Paged,
} from "../api"
import { DeleteLiteratureDialog } from "../DeleteLiteratureDialog"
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

type BatchStatus = "waiting" | "running" | "ok" | "failed"

type BatchItem = {
  id: string
  name: string
  status: BatchStatus
  message: string
}

type BatchState = {
  phase: "fetching" | "running" | "done"
  total: number
  done: number
  items: BatchItem[]
  summary: string
}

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
  const [confirming, setConfirming] = useState<Literature | null>(null)
  const [error, setError] = useState("")
  const [formError, setFormError] = useState("")
  const [batch, setBatch] = useState<BatchState | null>(null)
  const [batchError, setBatchError] = useState("")
  const listPath = `/projects/${projectId}/literature`
  // 读列表领一个序号，只采纳最后一次的结果：删除后重读、检索、翻页先发后到的不互相覆盖。
  const latestRequest = useRef(0)
  // 批量补齐的「关页面就停」：卸载时把这次运行标成取消，还在路上的请求回来也不再改页面。
  const batchRun = useRef<{ cancelled: boolean } | null>(null)

  useEffect(() => {
    return () => {
      if (batchRun.current !== null) batchRun.current.cancelled = true
    }
  }, [])

  const fetchPage = useCallback(
    (params: URLSearchParams) => {
      const requestId = (latestRequest.current += 1)
      listProjectLiterature(projectId, params)
        .then((result) => {
          if (requestId === latestRequest.current) setPaged(result)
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
    fetchPage(parsed.params)
  }, [queryString, fetchPage])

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
      fetchPage(parsed.params)
      return
    }
    setSearchParams(parsed.params)
  }

  function goPage(next: number) {
    const params = new URLSearchParams(queryString)
    params.set("page", String(next))
    setSearchParams(params)
  }

  // 删除后重读当前页：用和上一次读取相同的检索参数，只重读列表，不回填检索表单里没提交的输入。
  function reread() {
    const parsed = validatedSearch(applied)
    if (!parsed.ok) return
    parsed.params.set("page", String(page))
    fetchPage(parsed.params)
  }

  function deleted() {
    setConfirming(null)
    if (paged?.items.length === 1 && page > 1) goPage(page - 1)
    else reread()
  }

  async function startBatchGa() {
    const run = { cancelled: false }
    batchRun.current = run
    setBatchError("")
    setBatch({ phase: "fetching", total: 0, done: 0, items: [], summary: "" })
    try {
      // 先把「还没有 GA 对」的文献整批取完再开始生成：生成会改变筛选结果，边取边生成会漏页。
      const all: Literature[] = []
      let nextPage = 1
      while (!run.cancelled) {
        const params = new URLSearchParams({
          without_ga_pairs: "true",
          page: String(nextPage),
          page_size: "100",
        })
        const result = await listProjectLiterature(projectId, params)
        all.push(...result.items)
        if (result.items.length === 0 || all.length >= result.total) break
        nextPage += 1
      }
      if (run.cancelled) return
      if (all.length === 0) {
        setBatch({
          phase: "done",
          total: 0,
          done: 0,
          items: [],
          summary: "所有文献都已有 GA 对，没有要补的。",
        })
        return
      }
      setBatch({
        phase: "running",
        total: all.length,
        done: 0,
        items: all.map((literature) => ({
          id: literature.id,
          name: literature.name,
          status: "waiting",
          message: "",
        })),
        summary: "",
      })
      let nextIndex = 0
      let doneCount = 0
      let failedCount = 0

      function mark(id: string, status: BatchStatus, message: string) {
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
        while (!run.cancelled) {
          const index = nextIndex
          nextIndex += 1
          if (index >= all.length) return
          const literature = all[index]
          setBatch((current) =>
            current === null
              ? current
              : {
                  ...current,
                  items: current.items.map((item) =>
                    item.id === literature.id ? { ...item, status: "running" } : item,
                  ),
                },
          )
          try {
            const pairs = await generateGaPairs(projectId, literature.id, "overwrite")
            if (run.cancelled) return
            mark(literature.id, "ok", `生成 ${pairs.length} 对`)
          } catch (caught) {
            if (run.cancelled) return
            failedCount += 1
            mark(literature.id, "failed", errorMessage(caught))
          }
        }
      }

      // 固定并发 3；关页面后 run.cancelled 为真，未开始的篇不再发请求。
      await Promise.all([worker(), worker(), worker()])
      if (run.cancelled) return
      setBatch((current) =>
        current === null
          ? current
          : {
              ...current,
              phase: "done",
              summary:
                failedCount === 0
                  ? `结束：${all.length} 篇全部生成成功。`
                  : `结束：成功 ${all.length - failedCount} 篇，失败 ${failedCount} 篇；失败原因见上表。`,
            },
      )
    } catch (caught) {
      if (run.cancelled) return
      setBatch(null)
      setBatchError(errorMessage(caught))
    }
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
        <div className="actions">
          <button
            className="btn"
            type="button"
            disabled={batch !== null && batch.phase !== "done"}
            onClick={() => void startBatchGa()}
          >
            {batch !== null && batch.phase !== "done"
              ? "正在为没有 GA 对的文献生成…"
              : "为没有 GA 对的文献生成"}
          </button>
          <Link className="btn primary" to={`${listPath}/import`}>
            导入
          </Link>
        </div>
      </div>
      {batchError ? <p className="miss">{batchError}</p> : null}
      {batch !== null ? (
        <section className="card">
          <div className="group-head">
            <h2>批量补齐 GA 对</h2>
            {batch.phase === "fetching" ? (
              <span className="quiet">正在统计没有 GA 对的文献。</span>
            ) : null}
            {batch.phase === "running" ? (
              <span className="quiet">
                已完成 {batch.done} / 共 {batch.total} 篇
              </span>
            ) : null}
            {batch.phase === "done" ? <span className="quiet">已完成</span> : null}
          </div>
          <p className="hint">
            只处理这个项目里还没有任何 GA 对的文献（不受当前检索影响），逐篇覆盖生成 5 对，固定同时跑 3
            篇；关页面或切走会停止。
          </p>
          {batch.phase !== "done" ? (
            <div className="progress">
              <span />
            </div>
          ) : null}
          {batch.summary ? <p className="hint">{batch.summary}</p> : null}
          {batch.items.length > 0 ? (
            <div className="table-card">
              <table>
                <thead>
                  <tr>
                    <th scope="col">文献</th>
                    <th scope="col">结果</th>
                    <th scope="col">说明</th>
                  </tr>
                </thead>
                <tbody>
                  {batch.items.map((item) => (
                    <tr key={item.id}>
                      <td>{item.name}</td>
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
          ) : null}
        </section>
      ) : null}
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
          <table className="row-actions">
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
                      <button
                        className="btn danger"
                        type="button"
                        onClick={() => setConfirming(literature)}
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
        <PageNav
          page={page}
          pageSize={paged.page_size}
          total={paged.total}
          onPage={goPage}
        />
      ) : null}
      <DeleteLiteratureDialog
        projectId={projectId}
        literature={confirming}
        onClose={() => setConfirming(null)}
        onDeleted={deleted}
      />
    </>
  )
}

function readPage(params: URLSearchParams): number {
  const value = Number(params.get("page"))
  return Number.isInteger(value) && value >= 1 ? value : 1
}
