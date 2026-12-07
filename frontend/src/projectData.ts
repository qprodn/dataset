import { listProjectLiterature, type Literature } from "./api"

/** 取项目里的全部文献：下拉筛选和「选文献再选块」共用，接口每页上限 100。 */
export async function listAllProjectLiterature(projectId: string): Promise<Literature[]> {
  const all: Literature[] = []
  let page = 1
  for (;;) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: "100",
    })
    const result = await listProjectLiterature(projectId, params)
    all.push(...result.items)
    if (result.items.length === 0 || all.length >= result.total) return all
    page += 1
  }
}
