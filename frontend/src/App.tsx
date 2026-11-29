import { BrowserRouter, Route, Routes } from "react-router-dom"
import { Shell } from "./Shell"
import { Detail } from "./pages/Detail"
import { Import } from "./pages/Import"
import { LiteratureList } from "./pages/LiteratureList"
import { Projects } from "./pages/Projects"

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Projects />} />
          <Route path="literature" element={<LiteratureList />} />
          <Route path="literature/import" element={<Import />} />
          <Route path="literature/:id" element={<Detail />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
