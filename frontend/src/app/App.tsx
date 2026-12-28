import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import AudioEditorPage from '../modules/audio-editor'
import DiscoveryPage from '../modules/discovery'
import PlaylistPage from '../modules/discovery/PlaylistPage'
import DownloaderPage from '../modules/downloader'
import ImporterPage from '../modules/importer'
import LibraryPage from '../modules/library'
import { useEnabledModules } from '../shared/modules'
import { homePath, type ModuleKey, MODULES } from './modules'
import SettingsPage from './SettingsPage'
import { Shell } from './Shell'

/** A module's page, once Bears has said the module is enabled (so a disabled module's page never
 * asks its API for anything); for a disabled one, a note saying it's turned off. */
function ModulePage({ name, children }: { name: ModuleKey; children: ReactNode }) {
  const modules = useEnabledModules()
  if (modules === null) return null
  if (modules[name]) return children
  const label = MODULES.find((m) => m.key === name)?.label
  return (
    <section className="space-y-2" data-module-off={name}>
      <h1 className="text-2xl font-bold">{label}</h1>
      <p className="text-muted">
        {label} is turned off on this Bears: it’s listed in <code>BEARS_DISABLED_MODULES</code>.
      </p>
    </section>
  )
}

function Home() {
  const modules = useEnabledModules()
  return modules === null ? null : <Navigate to={homePath(modules)} replace />
}

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Home />} />
        {['/discovery', '/discovery/search', '/discovery/album/:id', '/discovery/artist/:id'].map((path) => (
          <Route key={path} path={path} element={<ModulePage name="discovery"><DiscoveryPage /></ModulePage>} />
        ))}
        <Route
          path="/discovery/playlists/:id"
          element={<ModulePage name="discovery"><PlaylistPage /></ModulePage>}
        />
        <Route path="/downloader" element={<ModulePage name="downloader"><DownloaderPage /></ModulePage>} />
        <Route path="/importer" element={<ModulePage name="importer"><ImporterPage /></ModulePage>} />
        <Route path="/library" element={<ModulePage name="library"><LibraryPage /></ModulePage>} />
        <Route path="/audio-editor" element={<ModulePage name="audio_editor"><AudioEditorPage /></ModulePage>} />

        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </Shell>
  )
}
