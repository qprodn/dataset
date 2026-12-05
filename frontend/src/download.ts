const UNSAFE_FILE_NAME = /[\\/:*?"<>|\u0000-\u001F]/g

export function safeFileName(name: string): string {
  return name.replace(UNSAFE_FILE_NAME, "_")
}

export function downloadText(fileName: string, content: string): void {
  const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }))
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = fileName
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
