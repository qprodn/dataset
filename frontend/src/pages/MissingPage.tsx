import { Link } from "react-router-dom"

export function MissingPage() {
  return (
    <>
      <h1>这个页面不存在</h1>
      <p className="lead">
        <Link to="/">返回项目列表</Link>
      </p>
    </>
  )
}
