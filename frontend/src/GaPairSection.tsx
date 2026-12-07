import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type MouseEvent as ReactMouseEvent,
  type SyntheticEvent,
} from "react"
import {
  deleteGaPair,
  errorMessage,
  generateGaPairs,
  listGaPairs,
  replaceGaPairs,
  setGaPairActive,
  type GaPair,
  type GaPairFields,
  type GaPairMode,
} from "./api"

type GaPairSectionProps = {
  projectId: string
  literatureId: string
}

type EditorState = {
  // null 表示新增；否则是要改的那一对的 id。
  id: string | null
  fields: GaPairFields
}

const EMPTY_FIELDS: GaPairFields = {
  genre_title: "",
  genre_desc: "",
  audience_title: "",
  audience_desc: "",
  is_active: true,
}

/** 文献详情页的「体裁–受众」区块：列表、手动增改、启停、删除、AI 生成、整组保存。 */
export function GaPairSection({ projectId, literatureId }: GaPairSectionProps) {
  const [pairs, setPairs] = useState<GaPair[] | null>(null)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [editor, setEditor] = useState<EditorState | null>(null)
  const [editorError, setEditorError] = useState("")
  const [confirmingSave, setConfirmingSave] = useState(false)
  const [deleting, setDeleting] = useState<GaPair | null>(null)
  const [askingMode, setAskingMode] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [generateError, setGenerateError] = useState("")
  const [toggling, setToggling] = useState("")

  const reload = useCallback(async () => {
    setError("")
    try {
      setPairs(await listGaPairs(projectId, literatureId))
    } catch (caught) {
      setError(errorMessage(caught))
    }
  }, [projectId, literatureId])

  useEffect(() => {
    void reload()
  }, [reload])

  const activeCount = pairs?.filter((pair) => pair.is_active).length ?? 0
  const busy = generating

  function openNewPair() {
    setNotice("")
    setEditorError("")
    setEditor({ id: null, fields: { ...EMPTY_FIELDS } })
  }

  function openEditor(pair: GaPair) {
    setNotice("")
    setEditorError("")
    setEditor({ id: pair.id, fields: fieldsOf(pair) })
  }

  function updateField<K extends keyof GaPairFields>(key: K, value: GaPairFields[K]) {
    setEditor((current) =>
      current === null ? current : { ...current, fields: { ...current.fields, [key]: value } },
    )
  }

  // 整组保存的内容：现有的对按顺序，编辑中的那对替换掉对应的位置；新增的接在最后。
  function draftGroup(state: EditorState): GaPairFields[] {
    const existing = (pairs ?? []).map(fieldsOf)
    if (state.id === null) return [...existing, state.fields]
    return existing.map((fields, index) => (pairs?.[index].id === state.id ? state.fields : fields))
  }

  function onSubmitEditor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (editor === null) return
    if (editor.fields.genre_title.trim() === "") {
      setEditorError("体裁标题必填")
      return
    }
    if (editor.fields.audience_title.trim() === "") {
      setEditorError("受众标题必填")
      return
    }
    setEditorError("")
    setConfirmingSave(true)
  }

  async function saveGroup() {
    if (editor === null) return
    const saved = await replaceGaPairs(projectId, literatureId, draftGroup(editor))
    setPairs(saved)
    setEditor(null)
    setConfirmingSave(false)
    setNotice(`已保存，共 ${saved.length} 对。`)
  }

  async function togglePair(pair: GaPair) {
    setToggling(pair.id)
    setError("")
    setNotice("")
    try {
      const updated = await setGaPairActive(
        projectId,
        literatureId,
        pair.id,
        !pair.is_active,
      )
      setPairs((current) =>
        current === null ? current : current.map((item) => (item.id === updated.id ? updated : item)),
      )
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setToggling("")
    }
  }

  async function generateNow(mode: GaPairMode) {
    setGenerateError("")
    setNotice("")
    const generated = await generateGaPairs(projectId, literatureId, mode)
    setPairs(generated)
    setAskingMode(false)
    setNotice(
      mode === "append"
        ? `已追加生成，现在共 ${generated.length} 对。`
        : `已覆盖生成，现在共 ${generated.length} 对。`,
    )
  }

  async function startGenerate() {
    if (pairs !== null && pairs.length > 0) {
      setGenerateError("")
      setAskingMode(true)
      return
    }
    setGenerating(true)
    try {
      await generateNow("append")
    } catch (caught) {
      setGenerateError(errorMessage(caught))
    } finally {
      setGenerating(false)
    }
  }

  return (
    <section className="card">
      <div className="group-head">
        <h2>体裁–受众（GA 对）</h2>
        <div className="actions">
          <button
            className="btn"
            type="button"
            disabled={busy || pairs === null || editor !== null}
            onClick={() => void startGenerate()}
          >
            {generating ? "生成中…" : "AI 生成"}
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy || pairs === null || editor !== null}
            onClick={openNewPair}
          >
            新增一行
          </button>
        </div>
      </div>
      <p className="hint">
        每对一个体裁和一个受众；生成问题时，每个启用的对各出一套问题。
      </p>
      {pairs === null ? null : activeCount === 0 ? (
        <p className="hint">当前没有启用的对：生成问题时每个文本块只出一套。</p>
      ) : (
        <p className="hint">
          当前启用 {activeCount} 对：生成问题时每个文本块会乘 {activeCount}，也就是每块出{" "}
          {activeCount} 套问题。
        </p>
      )}
      {error ? <p className="miss">{error}</p> : null}
      {generateError ? <p className="miss">{generateError}</p> : null}
      {notice ? <p className="hint">{notice}</p> : null}
      {generating ? (
        <>
          <p className="hint">正在让模型生成 5 对，可能要等一会。</p>
          <div className="progress">
            <span />
          </div>
        </>
      ) : null}
      {pairs === null && error === "" ? <p className="lead">正在读取 GA 对。</p> : null}
      {pairs !== null && pairs.length === 0 ? (
        <p className="lead">还没有 GA 对。点「AI 生成」生成 5 对，或点「新增一行」手动写。</p>
      ) : null}
      {pairs !== null && pairs.length > 0 ? (
        <div className="table-card">
          <table>
            <thead>
              <tr>
                <th scope="col">序号</th>
                <th scope="col">体裁</th>
                <th scope="col">受众</th>
                <th scope="col">启用</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              {pairs.map((pair) => (
                <tr key={pair.id}>
                  <td>{pair.pair_number}</td>
                  <td>
                    <div>{pair.genre_title}</div>
                    {pair.genre_desc ? <p className="hint">{pair.genre_desc}</p> : null}
                  </td>
                  <td>
                    <div>{pair.audience_title}</div>
                    {pair.audience_desc ? <p className="hint">{pair.audience_desc}</p> : null}
                  </td>
                  <td>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={pair.is_active}
                        disabled={busy || editor !== null || toggling === pair.id}
                        onChange={() => void togglePair(pair)}
                      />
                      {toggling === pair.id ? "切换中…" : pair.is_active ? "启用" : "停用"}
                    </label>
                  </td>
                  <td>
                    <div className="actions">
                      <button
                        className="btn"
                        type="button"
                        disabled={busy || editor !== null}
                        onClick={() => openEditor(pair)}
                      >
                        编辑
                      </button>
                      <button
                        className="btn danger"
                        type="button"
                        disabled={busy || editor !== null}
                        onClick={() => {
                          setNotice("")
                          setDeleting(pair)
                        }}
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
      {editor !== null ? (
        <form className="card" onSubmit={onSubmitEditor}>
          <h2>{editor.id === null ? "新增一对" : "编辑这一对"}</h2>
          <div className="grid-2">
            <div>
              <label>
                体裁标题
                <input
                  type="text"
                  value={editor.fields.genre_title}
                  required
                  autoFocus
                  onChange={(event) => updateField("genre_title", event.target.value)}
                />
              </label>
              <label>
                体裁描述
                <textarea
                  rows={3}
                  value={editor.fields.genre_desc}
                  placeholder="2 到 3 句话，可以不填"
                  onChange={(event) => updateField("genre_desc", event.target.value)}
                />
              </label>
            </div>
            <div>
              <label>
                受众标题
                <input
                  type="text"
                  value={editor.fields.audience_title}
                  required
                  onChange={(event) => updateField("audience_title", event.target.value)}
                />
              </label>
              <label>
                受众描述
                <textarea
                  rows={3}
                  value={editor.fields.audience_desc}
                  placeholder="2 到 3 句话，可以不填"
                  onChange={(event) => updateField("audience_desc", event.target.value)}
                />
              </label>
            </div>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={editor.fields.is_active}
              onChange={(event) => updateField("is_active", event.target.checked)}
            />
            保存后启用
          </label>
          <p className="hint">
            新增和编辑都按整组保存：提交后旧的 GA 对会被替换，已有问题的 GA 归属会被清空。
          </p>
          {editorError ? <p className="miss">{editorError}</p> : null}
          <div className="btn-row end">
            <button className="btn" type="button" onClick={() => setEditor(null)}>
              取消
            </button>
            <button className="btn primary" type="submit">
              保存
            </button>
          </div>
        </form>
      ) : null}
      {confirmingSave && editor !== null ? (
        <ConfirmReplaceDialog
          count={draftGroup(editor).length}
          onClose={() => setConfirmingSave(false)}
          onConfirm={saveGroup}
        />
      ) : null}
      {deleting !== null ? (
        <DeletePairDialog
          projectId={projectId}
          literatureId={literatureId}
          pair={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={() => {
            setDeleting(null)
            setNotice("已删除这一对，已有问题对它的 GA 归属已清空。")
            void reload()
          }}
        />
      ) : null}
      {askingMode ? (
        <GenerateModeDialog
          onClose={() => setAskingMode(false)}
          onGenerate={generateNow}
        />
      ) : null}
    </section>
  )
}

function fieldsOf(pair: GaPair): GaPairFields {
  return {
    genre_title: pair.genre_title,
    genre_desc: pair.genre_desc,
    audience_title: pair.audience_title,
    audience_desc: pair.audience_desc,
    is_active: pair.is_active,
  }
}

type ConfirmReplaceDialogProps = {
  count: number
  onClose: () => void
  onConfirm: () => Promise<void>
}

function ConfirmReplaceDialog({ count, onClose, onConfirm }: ConfirmReplaceDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog === null || dialog.open) return
    dialog.showModal()
    cancelRef.current?.focus()
  }, [])

  useEffect(() => {
    if (error !== "") cancelRef.current?.focus()
  }, [error])

  function dismiss() {
    if (pending) return
    dialogRef.current?.close()
    onClose()
  }

  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault()
    dismiss()
  }

  function backdrop(event: ReactMouseEvent<HTMLDialogElement>) {
    const bounds = event.currentTarget.getBoundingClientRect()
    const outside =
      event.clientX < bounds.left ||
      event.clientX > bounds.right ||
      event.clientY < bounds.top ||
      event.clientY > bounds.bottom
    if (outside) dismiss()
  }

  async function confirm() {
    setPending(true)
    setError("")
    try {
      await onConfirm()
      dialogRef.current?.close()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="sheet danger"
      aria-labelledby={titleId}
      onCancel={cancel}
      onClick={backdrop}
    >
      <h1 id={titleId}>保存整组 GA 对</h1>
      <p className="lead">
        会替换整组 GA 对（保存后共 {count} 对），已有问题的 GA 归属会被清空；问题本身不删。保存后不能撤销。
      </p>
      <p className="hint">追加模式生成的 GA 对不受影响，只影响这次整组保存前的旧对。</p>
      {error ? <p className="miss">{error}</p> : null}
      <div className="btn-row">
        <button ref={cancelRef} className="btn" type="button" disabled={pending} onClick={dismiss}>
          取消
        </button>
        <button
          className="btn danger primary"
          type="button"
          disabled={pending}
          onClick={() => void confirm()}
        >
          确认替换
        </button>
      </div>
    </dialog>
  )
}

type DeletePairDialogProps = {
  projectId: string
  literatureId: string
  pair: GaPair
  onClose: () => void
  onDeleted: () => void
}

function DeletePairDialog({
  projectId,
  literatureId,
  pair,
  onClose,
  onDeleted,
}: DeletePairDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog === null || dialog.open) return
    dialog.showModal()
    cancelRef.current?.focus()
  }, [])

  useEffect(() => {
    if (error !== "") cancelRef.current?.focus()
  }, [error])

  function dismiss() {
    if (pending) return
    dialogRef.current?.close()
    onClose()
  }

  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault()
    dismiss()
  }

  function backdrop(event: ReactMouseEvent<HTMLDialogElement>) {
    const bounds = event.currentTarget.getBoundingClientRect()
    const outside =
      event.clientX < bounds.left ||
      event.clientX > bounds.right ||
      event.clientY < bounds.top ||
      event.clientY > bounds.bottom
    if (outside) dismiss()
  }

  async function remove() {
    setPending(true)
    setError("")
    try {
      await deleteGaPair(projectId, literatureId, pair.id)
      dialogRef.current?.close()
      onDeleted()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="sheet danger"
      aria-labelledby={titleId}
      onCancel={cancel}
      onClick={backdrop}
    >
      <h1 id={titleId}>
        删除第 {pair.pair_number} 对（{pair.genre_title} / {pair.audience_title}）
      </h1>
      <p className="lead">
        删除后不能撤销。这篇文献里已有问题对它的 GA 归属会被清空，问题本身不删。
      </p>
      {error ? <p className="miss">{error}</p> : null}
      <div className="btn-row">
        <button ref={cancelRef} className="btn" type="button" disabled={pending} onClick={dismiss}>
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
      </div>
    </dialog>
  )
}

type GenerateModeDialogProps = {
  onClose: () => void
  onGenerate: (mode: GaPairMode) => Promise<void>
}

function GenerateModeDialog({ onClose, onGenerate }: GenerateModeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const [pending, setPending] = useState<GaPairMode | null>(null)
  const [error, setError] = useState("")
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog === null || dialog.open) return
    dialog.showModal()
    cancelRef.current?.focus()
  }, [])

  function dismiss() {
    if (pending !== null) return
    dialogRef.current?.close()
    onClose()
  }

  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault()
    dismiss()
  }

  function backdrop(event: ReactMouseEvent<HTMLDialogElement>) {
    const bounds = event.currentTarget.getBoundingClientRect()
    const outside =
      event.clientX < bounds.left ||
      event.clientX > bounds.right ||
      event.clientY < bounds.top ||
      event.clientY > bounds.bottom
    if (outside) dismiss()
  }

  async function generate(mode: GaPairMode) {
    setPending(mode)
    setError("")
    try {
      await onGenerate(mode)
      dialogRef.current?.close()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(null)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="sheet"
      aria-labelledby={titleId}
      onCancel={cancel}
      onClick={backdrop}
    >
      <h1 id={titleId}>AI 生成 5 对 GA</h1>
      <p className="lead">这篇文献已经有 GA 对。要追加在现有对后面，还是先清空整组再生成？</p>
      <p className="hint">追加不替换已有对，已有问题的归属不受影响。</p>
      <p className="hint">覆盖会先清空现有对，已有问题的 GA 归属会被清空，问题本身不删。</p>
      {pending !== null ? (
        <>
          <p className="hint">正在让模型生成，可能要等一会。</p>
          <div className="progress">
            <span />
          </div>
        </>
      ) : null}
      {error ? <p className="miss">{error}</p> : null}
      <div className="btn-row">
        <button
          ref={cancelRef}
          className="btn"
          type="button"
          disabled={pending !== null}
          onClick={dismiss}
        >
          取消
        </button>
        <button
          className="btn"
          type="button"
          disabled={pending !== null}
          onClick={() => void generate("append")}
        >
          {pending === "append" ? "生成中…" : "追加 5 对"}
        </button>
        <button
          className="btn danger primary"
          type="button"
          disabled={pending !== null}
          onClick={() => void generate("overwrite")}
        >
          {pending === "overwrite" ? "生成中…" : "覆盖并生成 5 对"}
        </button>
      </div>
    </dialog>
  )
}
