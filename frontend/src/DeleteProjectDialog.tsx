import { useState } from "react"
import { ApiError, deleteProject, errorMessage, type Project } from "./api"
import { SheetDialog } from "./SheetDialog"

type DeleteProjectDialogProps = {
  project: Project
  onClose: () => void
  onDeleted: (project: Project) => void
}

export function DeleteProjectDialog({
  project,
  onClose,
  onDeleted,
}: DeleteProjectDialogProps) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")

  async function remove() {
    setPending(true)
    setError("")
    try {
      await deleteProject(project.id)
      onDeleted(project)
    } catch (caught) {
      // 别的标签页已经删掉了：当作删成功，让列表刷新。
      if (caught instanceof ApiError && caught.status === 404) {
        onDeleted(project)
        return
      }
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <SheetDialog
      title={`删除《${project.name}》`}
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
      <p className="lead">
        项目会从列表里消失，删除后不能在界面上访问或恢复。
      </p>
      <p className="hint">这个项目里有 {project.literature_count} 篇原始文献。</p>
      {error ? <p className="miss">{error}</p> : null}
    </SheetDialog>
  )
}
