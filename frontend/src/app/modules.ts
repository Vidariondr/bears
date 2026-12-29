import type { EnabledModules } from '../shared/modules'

/** A module's name as Bears knows it (`BEARS_DISABLED_MODULES`, `GET /api/modules`). */
export type ModuleKey = keyof EnabledModules

export type ModuleEntry = { key: ModuleKey; label: string; path: string }

export const MODULES: ModuleEntry[] = [
  { key: 'discovery', label: 'Discovery', path: '/discovery' },
  { key: 'downloader', label: 'Downloader', path: '/downloader' },
  { key: 'importer', label: 'Importer', path: '/importer' },
  { key: 'library', label: 'Library', path: '/library' },
  { key: 'audio_editor', label: 'Audio Editor', path: '/audio-editor' },
]

/** A module's name as the page shows it. */
export function moduleLabel(key: ModuleKey): string {
  const entry = MODULES.find((m) => m.key === key)
  if (!entry) throw new Error(`No module ${key}`)
  return entry.label
}

/** The modules to show in the nav: the enabled ones; none until Bears has said which. */
export function enabledModules(modules: EnabledModules | null): ModuleEntry[] {
  return modules ? MODULES.filter((m) => modules[m.key]) : []
}

/** Where `/` goes: the first enabled module, or Settings when every module is disabled. */
export function homePath(modules: EnabledModules): string {
  return enabledModules(modules)[0]?.path ?? '/settings'
}
