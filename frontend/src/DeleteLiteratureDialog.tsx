import {
  useEffect,
  useId,
  useRef,
  useState,
  type MouseEvent,
  type SyntheticEvent,
} from "react"
import { deleteProjectLiterature, errorMessage, type Literature } from "./api"

type DeleteLiteratureDialogProps = {
  projectId: string
  // 要删的那篇；null 表示弹窗关着。
  literature: Literature | null
  onClose: () => void
  onDeleted: () => void
}

export function DeleteLiteratureDialog({
  projectId,
  literature,
  onClose,
  onDeleted,
}: DeleteLiteratureDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const [deleteChunks, setDeleteChunks] = useState(true)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog === null) return
    if (literature === null) {
      if (dialog.open) dialog.close()
      return
    }
    if (dialog.open) return
    setDeleteChunks(true)
    setError("")
    setPending(false)
    dialog.showModal()
    cancelRef.current?.focus()
  }, [literature])

  function dismiss() {
    if (!pending) dialogRef.current?.close()
  }

  // Esc 触发的是 cancel 事件；删除进行中不让它关。
  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    if (pending) event.preventDefault()
  }

  // 点在弹窗自己的内边距上时 target 也是 dialog，所以按坐标判断是不是点在外面。
  function backdrop(event: MouseEvent<HTMLDialogElement>) {
    const bounds = event.currentTarget.getBoundingClientRect()
    const outside =
      event.clientX < bounds.left ||
      event.clientX > bounds.right ||
      event.clientY < bounds.top ||
      event.clientY > bounds.bottom
    if (outside) dismiss()
  }

  async function remove() {
    if (literature === null) return
    setPending(true)
    setError("")
    try {
      await deleteProjectLiterature(projectId, literature.id, !deleteChunks)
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
      onClose={onClose}
      onCancel={cancel}
      onClick={backdrop}
    >
      {literature === null ? null : (
        <>
          <h1 id={titleId}>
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
          <label className="check">
            <input
              type="checkbox"
              checked={deleteChunks}
              onChange={(event) => setDeleteChunks(event.target.checked)}
            />
            同时删除它的全部文本块
          </label>
          <p className="hint">勾上：文本块和它们的文本块 metadata 一起删掉。</p>
          <p className="hint">不勾：文本块留在项目里，记着来源文献名称，不能再重新切分。</p>
          {error ? <p className="miss">{error}</p> : null}
          <div className="btn-row">
            <button
              ref={cancelRef}
              className="btn"
              type="button"
              disabled={pending}
              onClick={dismiss}
            >
              取消
            </button>
            <button
              className="btn danger primary"
              type="button"
              disabled={pending}
              onClick={remove}
            >
              删除
            </button>
          </div>
        </>
      )}
    </dialog>
  )
}
