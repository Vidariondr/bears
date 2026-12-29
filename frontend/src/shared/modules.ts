import { useEffect, useState } from 'react'
import { apiGet } from './api'

/** Which modules are enabled (those not in `BEARS_DISABLED_MODULES`), from `GET /api/modules`. */
export type EnabledModules = {
  discovery: boolean
  downloader: boolean
  importer: boolean
  library: boolean
  audio_editor: boolean
}

let loading: Promise<EnabledModules> | null = null
// Once loaded, a component mounted later has it from its first render (no blank frame).
let known: EnabledModules | null = null

/** Every module enabled: what a failed `/api/modules` counts as (and the tests' starting point). */
export const ALL_ON: EnabledModules = {
  discovery: true,
  downloader: true,
  importer: true,
  library: true,
  audio_editor: true,
}

/** The enabled modules, fetched once per page load; null until known. When Bears can't be asked,
 * every module counts as enabled, so its pages show their own errors rather than nothing. */
export function useEnabledModules(): EnabledModules | null {
  const [modules, setModules] = useState<EnabledModules | null>(known)
  useEffect(() => {
    if (known !== null) return
    let live = true
    loading ??= apiGet<EnabledModules>('/modules').then(
      (loaded) => (known = loaded),
      () => {
        loading = null // try again next time
        return ALL_ON
      },
    )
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
