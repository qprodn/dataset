import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { Shell } from "./Shell"
import { Detail } from "./pages/Detail"
import { Import } from "./pages/Import"
import { LiteratureList } from "./pages/LiteratureList"
import { NewProject } from "./pages/NewProject"
import { ProjectImport } from "./pages/ProjectImport"
import { ProjectLiterature } from "./pages/ProjectLiterature"
import { ProjectLiteratureDetail } from "./pages/ProjectLiteratureDetail"
import { ProjectShell, ProjectTab } from "./pages/ProjectShell"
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
          <Route path="projects/new" element={<NewProject />} />
        </Route>
        <Route path="projects/:projectId" element={<ProjectShell />}>
          <Route index element={<Navigate to="literature" replace />} />
          <Route path="literature" element={<ProjectLiterature />} />
          <Route path="literature/import" element={<ProjectImport />} />
          <Route path="literature/:literatureId" element={<ProjectLiteratureDetail />} />
          <Route path=":tab" element={<ProjectTab />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
