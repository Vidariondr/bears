import { useEffect, useState } from 'react'
import { getModuleStatus } from './api'
import { BearMark } from './BearMark'

type Props = {
  title: string
  apiPath: string
  description: string
}

type Health = 'loading' | 'ok' | 'error'

const HEALTH: Record<Health, { label: string; dot: string }> = {
  loading: { label: 'Checking the backend…', dot: 'bg-muted animate-pulse' },
  ok: { label: 'Backend reachable', dot: 'bg-success' },
  error: { label: 'Backend not reachable', dot: 'bg-danger' },
}

/** Placeholder page for a module that has no UI yet: what it will do, and whether its backend
 * router answers. */
export function ModulePage({ title, apiPath, description }: Props) {
  const [health, setHealth] = useState<Health>('loading')

  useEffect(() => {
    let cancelled = false
    getModuleStatus(apiPath)
      .then(() => {
        if (!cancelled) setHealth('ok')
      })
      .catch(() => {
        if (!cancelled) setHealth('error')
      })
    return () => {
      cancelled = true
    }
  }, [apiPath])

  return (
    <section className="max-w-3xl space-y-4">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold text-fg">{title}</h1>
        <p className="text-muted">{description}</p>
      </div>

      <div className="flex flex-col items-center gap-3 rounded border border-dashed border-line px-6 py-12 text-center">
        <BearMark className="size-14 opacity-80" />
        <p className="font-semibold">Not built yet.</p>
        <p className="max-w-sm text-sm text-muted">
          This page is a placeholder until {title} gets its own screens.
        </p>
        <p
          role="status"
          className="mt-1 inline-flex items-center gap-2 rounded-full border border-line bg-raised px-3 py-1 text-xs"
        >
          <span aria-hidden="true" className={`size-2 rounded-full ${HEALTH[health].dot}`} />
          {HEALTH[health].label}
        </p>
      </div>
    </section>
  )
}
