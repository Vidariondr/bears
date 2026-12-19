export type ModuleKey = 'discovery' | 'downloader' | 'importer' | 'library' | 'audio-editor'

export const MODULES: { key: ModuleKey; label: string; path: string }[] = [
  { key: 'discovery', label: 'Discovery', path: '/discovery' },
  { key: 'downloader', label: 'Downloader', path: '/downloader' },
  { key: 'importer', label: 'Importer', path: '/importer' },
  { key: 'library', label: 'Library', path: '/library' },
  { key: 'audio-editor', label: 'Audio Editor', path: '/audio-editor' },
]
