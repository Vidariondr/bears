export type ModuleKey = 'discovery' | 'downloader' | 'importer' | 'tag-editor' | 'audio-editor'

export const MODULES: { key: ModuleKey; label: string; path: string }[] = [
  { key: 'discovery', label: 'Discovery', path: '/discovery' },
  { key: 'downloader', label: 'Downloader', path: '/downloader' },
  { key: 'importer', label: 'Importer', path: '/importer' },
  { key: 'tag-editor', label: 'Tag Editor', path: '/tag-editor' },
  { key: 'audio-editor', label: 'Audio Editor', path: '/audio-editor' },
]
