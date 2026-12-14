import { useEffect, useState } from 'react'
import { getModuleStatus } from './api'

type Props = {
  title: string
  apiPath: string
  description: string
}

type Health = 'loading' | 'ok' | 'error'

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

  const healthColor =
    health === 'ok'
      ? 'text-success'
      : health === 'error'
        ? 'text-danger'
        : 'text-muted'

  return (
    <section className="space-y-3">
      <h1 className="text-2xl font-bold text-fg">{title}</h1>
      <p className="text-muted">{description}</p>
      <p className="text-sm">
        Backend status: <span className={healthColor}>{health}</span>
      </p>
    </section>
  )
}
