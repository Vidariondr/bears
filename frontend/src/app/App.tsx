import { Navigate, Route, Routes } from 'react-router'
import AudioEditorPage from '../modules/audio-editor'
import DiscoveryPage from '../modules/discovery'
import DownloaderPage from '../modules/downloader'
import ImporterPage from '../modules/importer'
import TagEditorPage from '../modules/tag-editor'
import SettingsPage from './SettingsPage'
import { Shell } from './Shell'

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Navigate to="/discovery" replace />} />
        <Route path="/discovery" element={<DiscoveryPage />} />
        <Route path="/downloader" element={<DownloaderPage />} />
        <Route path="/importer" element={<ImporterPage />} />
        <Route path="/tag-editor" element={<TagEditorPage />} />
        <Route path="/audio-editor" element={<AudioEditorPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </Shell>
  )
}
