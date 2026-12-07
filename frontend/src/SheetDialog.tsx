import {
  useEffect,
  useId,
  useRef,
  type MouseEvent,
  type ReactNode,
  type SyntheticEvent,
} from "react"

type SheetDialogProps = {
  title: ReactNode
  onClose: () => void
  /** 进行中的请求落库前不许关：Esc、点遮罩和取消按钮都先让路。 */
  busy?: boolean
  danger?: boolean
  children: ReactNode
  footer: ReactNode
}

/** 原生 <dialog> 弹窗外壳，打开即 showModal。样式沿用现有的 .sheet。 */
export function SheetDialog({
  title,
  onClose,
  busy = false,
  danger = false,
  children,
  footer,
}: SheetDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog !== null && !dialog.open) dialog.showModal()
  }, [])

  function dismiss() {
    if (busy) return
    dialogRef.current?.close()
    onClose()
  }

  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault()
    dismiss()
  }

  function backdrop(event: MouseEvent<HTMLDialogElement>) {
    const bounds = event.currentTarget.getBoundingClientRect()
    const outside =
      event.clientX < bounds.left ||
      event.clientX > bounds.right ||
      event.clientY < bounds.top ||
      event.clientY > bounds.bottom
    if (outside) dismiss()
  }

  return (
    <dialog
      ref={dialogRef}
      className={danger ? "sheet danger" : "sheet"}
      aria-labelledby={titleId}
      onCancel={cancel}
      onClick={backdrop}
    >
      <h1 id={titleId}>{title}</h1>
      {children}
      <div className="btn-row">{footer}</div>
    </dialog>
  )
}
