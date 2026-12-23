import { Link } from 'react-router'
import type { DownloadState } from './downloadState'

/** A row's Download request pill: requested, waiting for a pick (a link to the Downloader page),
 * waiting in import (a link to the importer), or failed (its error as the tooltip), with Retry when `onRetry` is given. Clicks stay off the
 * row, which may open something of its own (the Library's track modal). */
export function DownloadStatus({
  state,
  label,
  onRetry = null,
  className = '',
}: {
  state: DownloadState
  label: string
  onRetry?: (() => void) | null
  className?: string
}) {
  const pill = `${className} inline-flex items-center gap-1 rounded-full border px-2 py-px text-[0.6875rem] whitespace-nowrap not-italic`
  if (state.status === 'arrived' || state.status === 'waiting') {
    return (
      <Link
        to={state.status === 'arrived' ? '/importer' : '/downloader'}
        onClick={(e) => e.stopPropagation()}
        className={`${pill} border-accent/60 text-fg hover:bg-fg/5`}
      >
        {label} →
      </Link>
    )
  }
  if (state.status === 'failed') {
    return (
      <span title={state.error ?? undefined} className={`${pill} border-danger/60 text-danger`}>
        {label}
        {onRetry && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onRetry()
            }}
            className="underline hover:text-fg"
          >
            Retry
          </button>
        )}
      </span>
    )
  }
  return <span className={`${pill} border-line text-muted`}>{label}</span>
}
