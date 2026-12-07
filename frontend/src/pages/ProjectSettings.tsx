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
import { useOutletContext, useParams } from "react-router-dom"
import {
  createProjectModel,
  deleteProjectModel,
  errorMessage,
  getProject,
  getProjectSettings,
  resetProjectQuestionPrompt,
  selectProjectModel,
  testProjectModel,
  updateProjectModel,
  updateProjectSettings,
  type ModelChanges,
  type ProjectModel,
  type ProjectSettings as ProjectSettingsData,
  type QuestionLanguage,
} from "../api"
import type { ProjectShellContext } from "./ProjectShell"

const LANGUAGES: { value: QuestionLanguage; label: string }[] = [
  { value: "source", label: "跟随原文" },
  { value: "zh", label: "中文" },
  { value: "en", label: "英文" },
]

type TestState = {
  pending: boolean
  ok: boolean
  message: string
}

export function ProjectSettings() {
  const { projectId = "" } = useParams()
  const { project, updateProject, models, modelsError, reloadModels } =
    useOutletContext<ProjectShellContext>()
  const [editor, setEditor] = useState<{ model: ProjectModel | null } | null>(null)
  const [deleting, setDeleting] = useState<ProjectModel | null>(null)
  const [tests, setTests] = useState<Record<string, TestState>>({})
  const [selecting, setSelecting] = useState("")
  const [listError, setListError] = useState("")

  const [settings, setSettings] = useState<ProjectSettingsData | null>(null)
  const [prompt, setPrompt] = useState("")
  const [language, setLanguage] = useState<QuestionLanguage>("source")
  const [settingsError, setSettingsError] = useState("")
  const [settingsNotice, setSettingsNotice] = useState("")
  const [settingsPending, setSettingsPending] = useState(false)
  const [resetting, setResetting] = useState(false)

  const reloadSettings = useCallback(async () => {
    setSettingsError("")
    try {
      const found = await getProjectSettings(projectId)
      setSettings(found)
      setPrompt(found.question_prompt)
      setLanguage(found.question_language)
    } catch (caught) {
      setSettingsError(errorMessage(caught))
    }
  }, [projectId])

  useEffect(() => {
    void reloadSettings()
  }, [reloadSettings])

  // 模型增删改后重新读项目：第一个模型自动选中、删掉当前模型清空选中，都以服务端为准。
  async function refreshProject() {
    try {
      updateProject(await getProject(projectId))
    } catch (caught) {
      setListError(errorMessage(caught))
    }
  }

  async function modelSaved() {
    setEditor(null)
    setListError("")
    await reloadModels()
    await refreshProject()
  }

  async function modelDeleted(model: ProjectModel) {
    setDeleting(null)
    setEditor((current) => (current?.model?.id === model.id ? null : current))
    setTests((current) => {
      const next = { ...current }
      delete next[model.id]
      return next
    })
    await reloadModels()
    await refreshProject()
  }

  async function test(model: ProjectModel) {
    setTests((current) => ({
      ...current,
      [model.id]: { pending: true, ok: false, message: "" },
    }))
    try {
      const result = await testProjectModel(projectId, model.id)
      setTests((current) => ({
        ...current,
        [model.id]: {
          pending: false,
          ok: true,
          message: `连通，耗时 ${formatLatency(result.latency_ms)} 毫秒`,
        },
      }))
    } catch (caught) {
      setTests((current) => ({
        ...current,
        [model.id]: { pending: false, ok: false, message: errorMessage(caught) },
      }))
    }
  }

  async function makeCurrent(model: ProjectModel) {
    setSelecting(model.id)
    setListError("")
    try {
      updateProject(await selectProjectModel(projectId, model.id))
    } catch (caught) {
      setListError(errorMessage(caught))
    } finally {
      setSelecting("")
    }
  }

  async function onSubmitSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSettingsPending(true)
    setSettingsError("")
    setSettingsNotice("")
    try {
      const updated = await updateProjectSettings(projectId, {
        question_prompt: prompt,
        question_language: language,
      })
      setSettings(updated)
      setPrompt(updated.question_prompt)
      setLanguage(updated.question_language)
      setSettingsNotice("已保存。")
    } catch (caught) {
      setSettingsError(errorMessage(caught))
    } finally {
      setSettingsPending(false)
    }
  }

  async function resetPrompt() {
    setResetting(true)
    setSettingsError("")
    setSettingsNotice("")
    try {
      await resetProjectQuestionPrompt(projectId)
      const found = await getProjectSettings(projectId)
      setSettings(found)
      setPrompt(found.question_prompt)
      setLanguage(found.question_language)
      setSettingsNotice("已恢复默认提示词。")
    } catch (caught) {
      setSettingsError(errorMessage(caught))
    } finally {
      setResetting(false)
    }
  }

  return (
    <div className="detail">
      <div className="page-head">
        <div>
          <h1>设置</h1>
          <p className="lead">
            模型预置在这个项目上，问题生成都用顶栏当前选中的那一个。模型密钥只写不回显。
          </p>
        </div>
      </div>

      <section className="card">
        <div className="group-head">
          <h2>模型</h2>
          <button
            className="btn primary"
            type="button"
            onClick={() => setEditor({ model: null })}
          >
            新增模型
          </button>
        </div>
        <p className="hint">
          OpenAI 兼容接口。第一个模型保存后自动成为本次使用的模型；之后新增的不改当前选择。
        </p>
        {modelsError ? (
          <div className="btn-row">
            <p className="miss">{modelsError}</p>
            <button className="btn" type="button" onClick={() => void reloadModels()}>
              重试
            </button>
          </div>
        ) : null}
        {listError ? <p className="miss">{listError}</p> : null}
        {models === null && modelsError === "" ? <p className="lead">正在读取模型。</p> : null}
        {models !== null && models.length === 0 && modelsError === "" ? (
          <p className="lead">还没有模型。点「新增模型」添加第一个。</p>
        ) : null}
        {models !== null && models.length > 0 ? (
          <div className="table-card">
            <table className="row-actions">
              <thead>
                <tr>
                  <th scope="col">显示名</th>
                  <th scope="col">地址</th>
                  <th scope="col">模型名</th>
                  <th scope="col">状态</th>
                  <th scope="col">操作</th>
                </tr>
              </thead>
              <tbody>
                {models.map((model) => {
                  const current = model.id === project.selected_model_id
                  const tested = tests[model.id]
                  return (
                    <tr key={model.id}>
                      <td>{model.name}</td>
                      <td>{model.base_url}</td>
                      <td>{model.model_name}</td>
                      <td>
                        {current ? (
                          <span className="chip">本次使用</span>
                        ) : (
                          <span className="quiet">已添加</span>
                        )}
                        {tested ? (
                          <p className={tested.ok ? "hint" : "miss"}>
                            {tested.pending ? "测试中…" : tested.message}
                          </p>
                        ) : null}
                      </td>
                      <td>
                        <div className="actions">
                          <button
                            className="btn"
                            type="button"
                            disabled={tested?.pending}
                            onClick={() => void test(model)}
                          >
                            测试
                          </button>
                          {current ? null : (
                            <button
                              className="btn"
                              type="button"
                              disabled={selecting !== ""}
                              onClick={() => void makeCurrent(model)}
                            >
                              {selecting === model.id ? "切换中…" : "设为当前"}
                            </button>
                          )}
                          <button
                            className="btn"
                            type="button"
                            onClick={() => setEditor({ model })}
                          >
                            编辑
                          </button>
                          <button
                            className="btn danger"
                            type="button"
                            onClick={() => setDeleting(model)}
                          >
                            删除
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : null}
        {editor ? (
          <ModelForm
            key={editor.model?.id ?? "new"}
            projectId={projectId}
            model={editor.model}
            onSaved={modelSaved}
            onCancel={() => setEditor(null)}
          />
        ) : null}
      </section>

      <section className="card">
        <div className="group-head">
          <h2>问题生成</h2>
          {settings?.question_prompt_customized ? (
            <span className="chip">提示词已自定义</span>
          ) : settings !== null ? (
            <span className="quiet">使用默认提示词</span>
          ) : null}
        </div>
        {settingsError ? <p className="miss">{settingsError}</p> : null}
        {settings === null && settingsError === "" ? (
          <p className="lead">正在读取问题生成设置。</p>
        ) : null}
        {settings !== null ? (
          <form onSubmit={onSubmitSettings}>
            <label>
              问题提示词
              <textarea
                rows={14}
                value={prompt}
                spellCheck={false}
                disabled={settingsPending}
                onChange={(event) => {
                  setPrompt(event.target.value)
                  setSettingsNotice("")
                }}
              />
            </label>
            <p className="hint">
              必须同时含 <code>{"{{text}}"}</code> 和 <code>{"{{count}}"}</code> 两个占位符。
              输出语言、JSON 输出格式和 GA 段落由服务端追加，这里改不了。
            </p>
            <label>
              输出语言
              <select
                value={language}
                disabled={settingsPending}
                onChange={(event) => {
                  setLanguage(event.target.value as QuestionLanguage)
                  setSettingsNotice("")
                }}
              >
                {LANGUAGES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            {settingsNotice ? <p className="hint">{settingsNotice}</p> : null}
            <div className="btn-row end">
              <button
                className="btn"
                type="button"
                disabled={
                  !settings.question_prompt_customized || settingsPending || resetting
                }
                onClick={() => void resetPrompt()}
              >
                恢复默认
              </button>
              <button
                className="btn primary"
                type="submit"
                disabled={settingsPending || resetting}
              >
                保存
              </button>
            </div>
          </form>
        ) : null}
      </section>

      <DeleteModelDialog
        projectId={projectId}
        model={deleting}
        isCurrent={deleting !== null && deleting.id === project.selected_model_id}
        onClose={() => setDeleting(null)}
        onDeleted={(model) => void modelDeleted(model)}
      />
    </div>
  )
}

type ModelFormProps = {
  projectId: string
  model: ProjectModel | null
  onSaved: () => Promise<void>
  onCancel: () => void
}

function ModelForm({ projectId, model, onSaved, onCancel }: ModelFormProps) {
  const [name, setName] = useState(model?.name ?? "")
  const [baseUrl, setBaseUrl] = useState(model?.base_url ?? "")
  const [apiKey, setApiKey] = useState("")
  const [modelName, setModelName] = useState(model?.model_name ?? "")
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPending(true)
    setError("")
    try {
      if (model === null) {
        await createProjectModel(projectId, {
          name,
          base_url: baseUrl,
          api_key: apiKey,
          model_name: modelName,
        })
      } else {
        const changes: ModelChanges = {
          name,
          base_url: baseUrl,
          model_name: modelName,
        }
        if (apiKey.trim() !== "") changes.api_key = apiKey
        await updateProjectModel(projectId, model.id, changes)
      }
      await onSaved()
    } catch (caught) {
      setError(errorMessage(caught))
      setPending(false)
    }
  }

  return (
    <form className="card" onSubmit={onSubmit}>
      <h2>{model === null ? "新增模型" : "编辑模型"}</h2>
      <label>
        显示名
        <input
          type="text"
          value={name}
          required
          autoFocus
          disabled={pending}
          onChange={(event) => setName(event.target.value)}
        />
      </label>
      <label>
        地址
        <input
          type="text"
          value={baseUrl}
          required
          placeholder="http://localhost:11434/v1"
          disabled={pending}
          onChange={(event) => setBaseUrl(event.target.value)}
        />
      </label>
      <label>
        模型名
        <input
          type="text"
          value={modelName}
          required
          placeholder="qwen2.5"
          disabled={pending}
          onChange={(event) => setModelName(event.target.value)}
        />
      </label>
      <label>
        密钥
        <input
          type="password"
          value={apiKey}
          required={model === null}
          autoComplete="off"
          placeholder={model === null ? "" : "留空表示不改"}
          disabled={pending}
          onChange={(event) => setApiKey(event.target.value)}
        />
      </label>
      <p className="hint">
        密钥只写不回显：保存后列表和这张表单都不会再显示它。
        {model === null ? "" : "编辑时留空表示不改，要换密钥才填。"}
      </p>
      {error ? <p className="miss">{error}</p> : null}
      <div className="btn-row end">
        <button className="btn" type="button" disabled={pending} onClick={onCancel}>
          取消
        </button>
        <button className="btn primary" type="submit" disabled={pending}>
          保存
        </button>
      </div>
    </form>
  )
}

type DeleteModelDialogProps = {
  projectId: string
  model: ProjectModel | null
  isCurrent: boolean
  onClose: () => void
  onDeleted: (model: ProjectModel) => void
}

function DeleteModelDialog({
  projectId,
  model,
  isCurrent,
  onClose,
  onDeleted,
}: DeleteModelDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const [openedId, setOpenedId] = useState<string | null>(null)
  const titleId = useId()

  const id = model?.id ?? null
  if (id !== openedId) {
    setOpenedId(id)
    setPending(false)
    setError("")
  }

  useEffect(() => {
    const dialog = dialogRef.current
    if (model === null || dialog === null || dialog.open) return
    dialog.showModal()
    cancelRef.current?.focus()
  }, [model])

  useEffect(() => {
    if (error !== "") cancelRef.current?.focus()
  }, [error])

  function closed() {
    if (!dialogRef.current?.open) onClose()
  }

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
    if (model === null) return
    setPending(true)
    try {
      await deleteProjectModel(projectId, model.id)
      dialogRef.current?.close()
      onDeleted(model)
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
      onClose={closed}
      onCancel={cancel}
      onClick={backdrop}
    >
      {model === null ? null : (
        <>
          <h1 id={titleId}>删除《{model.name}》</h1>
          <p className="lead">
            {isCurrent
              ? "这是本次使用的模型。删除后当前选择会清空，顶栏显示未选中，生成问题前要重新选一个。"
              : "删除这个模型不会改变当前选中的模型。删除后不能撤销。"}
          </p>
          <p className="hint">模型配置会一起删掉，问题生成和 GA 生成以后不再能用它。</p>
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
              onClick={() => void remove()}
            >
              删除
            </button>
          </div>
        </>
      )}
    </dialog>
  )
}

function formatLatency(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1)
}
