import { useCallback, useEffect, useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { dismissSpellings, flagSpellings, listSpellings, type SpellingGroup, type SpellingGroups } from './api'
import { spellingsLine, spellingText } from './spellingsText'

type Props = {
  /** Bumped when the Library changed (an edit, an Undo, a scan): the groups are listed again. */
  version: number
  /** Use this spelling: open Rename artist renaming the group's other spellings onto `keep`. */
  onUse: (spellings: string[], keep: string) => void
}

function names(group: SpellingGroup): string[] {
  return group.spellings.map((s) => s.name)
}

/**
 * Artists Spelled two ways: a line on the Library page, only when there are some, opening a
 * panel with one row per artist. Use this spelling keeps one through Rename artist; Not the same
 * artist hides the row until another spelling joins it, and Flag again shows it back.
 */
export function SpellingsPanel({ version, onUse }: Props) {
  const [loaded, setLoaded] = useState<SpellingGroups | null>(null)
  const [open, setOpen] = useState(false)
  const [showHidden, setShowHidden] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setLoaded(await listSpellings())
    } catch {
      // The next load tries again; the page works without the line.
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, version])

  async function toggle(group: SpellingGroup, hide: boolean) {
    setError(null)
    try {
      await (hide ? dismissSpellings : flagSpellings)(names(group))
      await load()
    } catch (err) {
      setError(errorDetail(err))
    }
  }

  if (!loaded || (loaded.groups.length === 0 && !open)) return null
  const { groups, hidden } = loaded

  return (
    <div className="rounded border border-line bg-raised text-sm">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="spellings-panel"
        onClick={() => setOpen((o) => !o)}
        className="w-full px-3 py-2 text-left text-warning hover:bg-fg/5"
      >
        {open ? '▾' : '▸'} {groups.length > 0 ? spellingsLine(groups.length) : 'No artist is spelled two ways'}
      </button>
      {open && (
        <div id="spellings-panel" className="space-y-2 border-t border-line px-3 py-2">
          {error && <p className="text-danger">{error}</p>}
          <ul aria-label="Spelled two ways" className="space-y-2">
            {groups.map((group) => (
              <li
                key={names(group).join('|')}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line pb-2 last:border-b-0"
              >
                {group.spellings.map((s, i) => (
                  <span key={s.name} className="flex min-w-0 flex-wrap items-center gap-1.5">
                    {i > 0 && <span className="text-muted">|</span>}
                    <span className="break-words">{spellingText(s)}</span>
                    <button
                      type="button"
                      aria-label={`Use this spelling: ${s.name}`}
                      onClick={() => onUse(names(group), s.name)}
                      className={i === 0 ? BUTTON_PRIMARY : BUTTON_SECONDARY}
                    >
                      Use this spelling
                    </button>
                  </span>
                ))}
                <button
                  type="button"
                  onClick={() => toggle(group, true)}
                  className={`${BUTTON_SECONDARY} ml-auto`}
                >
                  Not the same artist
                </button>
              </li>
            ))}
          </ul>
          {hidden.length > 0 && (
            <div>
              <button
                type="button"
                aria-expanded={showHidden}
                onClick={() => setShowHidden((s) => !s)}
                className="text-xs text-muted hover:text-fg"
              >
                {showHidden ? 'Hide' : 'Show'} {hidden.length} hidden
              </button>
              {showHidden && (
                <ul aria-label="Hidden spellings" className="mt-1 space-y-1">
                  {hidden.map((group) => (
                    <li key={names(group).join('|')} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-muted">
                      <span className="min-w-0 break-words">{group.spellings.map(spellingText).join(' | ')}</span>
                      <button type="button" onClick={() => toggle(group, false)} className={`${BUTTON_SECONDARY} ml-auto`}>
                        Flag again
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
