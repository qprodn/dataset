import { NavLink, Outlet } from "react-router-dom"

export function Shell() {
  return (
    <>
      <header className="topbar">
        <NavLink className="brand" to="/">
          数据集制作
        </NavLink>
        <nav className="tabs" aria-label="全局">
          <NavLink to="/" end>
            项目
          </NavLink>
          <NavLink to="/literature">文献库</NavLink>
        </nav>
      </header>
      <main className="wrap">
        <Outlet />
      </main>
    </>
  )
}
