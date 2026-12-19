import { useEffect, useState } from 'react'
import { apiGet } from './api'

/** Which modules are enabled (`BEARS_MODULE_<NAME>_ENABLED`), from `GET /api/modules`. */
export type EnabledModules = {
  discovery: boolean
  downloader: boolean
  importer: boolean
  library: boolean
  audio_editor: boolean
}

let loading: Promise<EnabledModules | null> | null = null

/** The enabled modules, fetched once per page load; null until known (or when it failed). */
export function useEnabledModules(): EnabledModules | null {
  const [modules, setModules] = useState<EnabledModules | null>(null)
  useEffect(() => {
    let live = true
    loading ??= apiGet<EnabledModules>('/modules').catch(() => {
      loading = null // try again next time
      return null
    })
    void loading.then((loaded) => {
      if (live) setModules(loaded)
    })
    return () => {
      live = false
    }
  }, [])
  return modules
}

/** Where "Send to audio editor" goes for a Library track; null hides it (module disabled). */
export function audioEditorLink(trackId: number, modules: EnabledModules | null): string | null {
  return modules?.audio_editor ? `/audio-editor?track=${trackId}` : null
}
