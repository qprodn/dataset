import { useState, type FormEvent } from "react"
import { Link, useNavigate } from "react-router-dom"
import { createProject, errorMessage } from "../api"

export function NewProject() {
  const navigate = useNavigate()
  const [name, setName] = useState("")
  const [error, setError] = useState("")
  const [pending, setPending] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (name.trim() === "") {
      setError("项目名称必填")
      return
    }
    setPending(true)
    setError("")
    try {
      const project = await createProject(name)
      navigate(`/projects/${project.id}`)
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>新建项目</h1>
          <p className="lead">只填名称。创建后进去导入文献，切分在文献页做，模型在设置页添加。</p>
        </div>
      </div>
      <form className="sheet" onSubmit={onSubmit}>
        <label>
          名称
          <input type="text" value={name} required onChange={(event) => setName(event.target.value)} />
        </label>
        {error ? <p className="miss">{error}</p> : null}
        <div className="btn-row">
          <button className="btn primary" type="submit" disabled={pending}>
            创建
          </button>
          <Link className="btn" to="/">
            取消
          </Link>
        </div>
      </form>
    </>
  )
}
