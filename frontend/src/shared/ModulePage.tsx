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
      ? 'text-green-700 dark:text-green-400'
      : health === 'error'
        ? 'text-red-700 dark:text-red-400'
        : 'text-bear-brown-300'

  return (
    <section className="space-y-3">
      <h1 className="text-2xl font-bold text-bear-brown-700 dark:text-bear-yellow-300">{title}</h1>
      <p className="text-bear-brown-500">{description}</p>
      <p className="text-sm">
        Backend status: <span className={healthColor}>{health}</span>
      </p>
    </section>
  )
}
