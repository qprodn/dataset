type PageNavProps = {
  page: number
  pageSize: number
  total: number
  onPage: (page: number) => void
}

/** 列表页脚的上下翻页：← 上一页、第 N / M 页 · 共 X 条、下一页 →。M 由 total 和每页条数算出。 */
export function PageNav({ page, pageSize, total, onPage }: PageNavProps) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <nav className="page-nav" aria-label="分页">
      <button className="btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        ← 上一页
      </button>
      <span>
        第 {page} / {pages} 页 · 共 {total} 条
      </span>
      <button className="btn" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        下一页 →
      </button>
    </nav>
  )
}
