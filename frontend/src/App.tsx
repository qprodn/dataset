import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { Shell } from "./Shell"
import { MissingPage } from "./pages/MissingPage"
import { NewProject } from "./pages/NewProject"
import { ProjectChunks } from "./pages/ProjectChunks"
import { ProjectImport } from "./pages/ProjectImport"
import { ProjectLiterature } from "./pages/ProjectLiterature"
import { ProjectLiteratureDetail } from "./pages/ProjectLiteratureDetail"
import { ProjectQuestions } from "./pages/ProjectQuestions"
import { ProjectSettings } from "./pages/ProjectSettings"
import { ProjectShell, ProjectTab } from "./pages/ProjectShell"
import { Projects } from "./pages/Projects"

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Projects />} />
          <Route path="projects/new" element={<NewProject />} />
          <Route path="*" element={<MissingPage />} />
        </Route>
        <Route path="projects/:projectId" element={<ProjectShell />}>
          <Route index element={<Navigate to="literature" replace />} />
          <Route path="literature" element={<ProjectLiterature />} />
          <Route path="literature/import" element={<ProjectImport />} />
          <Route path="literature/:literatureId" element={<ProjectLiteratureDetail />} />
          <Route path="chunks" element={<ProjectChunks />} />
          <Route path="questions" element={<ProjectQuestions />} />
          <Route path="settings" element={<ProjectSettings />} />
          <Route path=":tab" element={<ProjectTab />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
