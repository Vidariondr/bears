import { Navigate, Route, Routes } from 'react-router'
import AudioEditorPage from '../modules/audio-editor'
import DiscoveryPage from '../modules/discovery'
import DownloaderPage from '../modules/downloader'
import ImporterPage from '../modules/importer'
import TagEditorPage from '../modules/tag-editor'
import { Nav } from './Nav'

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="flex items-center gap-2 bg-bear-brown-900 px-4 py-3 text-bear-yellow-300">
        <span aria-hidden="true" className="text-xl">
          🐻🎧
        </span>
        <span className="text-lg font-semibold">Bears</span>
      </header>
      <Nav />
      <main className="p-6">
        <Routes>
          <Route path="/" element={<Navigate to="/discovery" replace />} />
          <Route path="/discovery" element={<DiscoveryPage />} />
          <Route path="/downloader" element={<DownloaderPage />} />
          <Route path="/importer" element={<ImporterPage />} />
          <Route path="/tag-editor" element={<TagEditorPage />} />
          <Route path="/audio-editor" element={<AudioEditorPage />} />
        </Routes>
      </main>
    </div>
  )
}
