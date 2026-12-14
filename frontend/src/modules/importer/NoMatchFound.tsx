import { useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from './tagFields'

type Props = {
  busy: boolean
  /** Omitted when the file can't be accepted (WAV/AIFF), which hides the button. */
  onEnterManually?: () => void
  onSearch: (query: string) => Promise<void>
}

/**
 * Shown above the Candidate list when no Candidate came from a real source (only the file's own
 * tags/filename). Puts the only two things that can help — search and manual entry — up front.
 */
export function NoMatchFound({ busy, onEnterManually, onSearch }: Props) {
  const [query, setQuery] = useState('')

  async function submit() {
    const q = query.trim()
    if (!q || busy) return
    await onSearch(q)
  }

  return (
    <div className="space-y-2 rounded border border-warning/60 bg-warning/10 p-3">
      <p className="font-semibold">No match found</p>
      <p className="text-sm text-fg">
        Bears couldn't identify this Incoming track — the Candidates below are only its own tags and
        filename. Search for it, or enter the tags yourself.
      </p>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <input
          type="text"
          value={query}
          autoFocus
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Artist and title…"
          className={`min-w-0 flex-1 ${INPUT}`}
        />
        <button type="submit" disabled={busy || !query.trim()} className={BUTTON_PRIMARY}>
          {busy ? 'Searching…' : 'Search'}
        </button>
      </form>
      {onEnterManually && (
        <button type="button" disabled={busy} onClick={onEnterManually} className={BUTTON_SECONDARY}>
          Enter tags manually
        </button>
      )}
    </div>
  )
}
