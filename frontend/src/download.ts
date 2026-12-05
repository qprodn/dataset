// U+0000–U+001F 是文件名里不能出现的控制字符，这里是有意匹配。
// eslint-disable-next-line no-control-regex
const UNSAFE_FILE_NAME_CHARS = /[\\/:*?"<>|\u0000-\u001F]/g

export function safeFileName(name: string): string {
  return name.replace(UNSAFE_FILE_NAME_CHARS, "_")
}

export function downloadText(fileName: string, content: string): void {
  const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }))
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = fileName
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  // 有些浏览器在 click 任务之后才解析 blob URL，延后回收，避免取消下载。
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
