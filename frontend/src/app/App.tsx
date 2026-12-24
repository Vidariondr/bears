import { Navigate, Route, Routes } from 'react-router'
import AudioEditorPage from '../modules/audio-editor'
import DiscoveryPage from '../modules/discovery'
import PlaylistPage from '../modules/discovery/PlaylistPage'
import DownloaderPage from '../modules/downloader'
import ImporterPage from '../modules/importer'
import LibraryPage from '../modules/library'
import SettingsPage from './SettingsPage'
import { Shell } from './Shell'

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<Navigate to="/discovery" replace />} />
        <Route path="/discovery" element={<DiscoveryPage />} />
        <Route path="/discovery/search" element={<DiscoveryPage />} />
        <Route path="/discovery/album/:id" element={<DiscoveryPage />} />
        <Route path="/discovery/artist/:id" element={<DiscoveryPage />} />
        <Route path="/discovery/playlists/:id" element={<PlaylistPage />} />
        <Route path="/downloader" element={<DownloaderPage />} />
        <Route path="/importer" element={<ImporterPage />} />
        <Route path="/library" element={<LibraryPage />} />
        <Route path="/audio-editor" element={<AudioEditorPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </Shell>
  )
}
