import { useSyncExternalStore } from 'react'

/**
 * The per-browser theme choice. "system" follows the OS (no attribute on <html>); "light" and
 * "dark" set `data-theme` on <html>, which index.css turns into a forced `color-scheme`.
 *
 * Stored in localStorage, not the server settings, so each browser keeps its own. The inline
 * script in index.html applies the stored choice before first paint and must stay in sync with
 * STORAGE_KEY and the attribute handling here.
 *
 * One module-level source of truth, so every theme control on the page (the rail and the phone
 * top bar) shows the same choice, and other tabs of this browser follow a change too.
 */
export type ThemeChoice = 'system' | 'light' | 'dark'

export const THEME_CHOICES: readonly ThemeChoice[] = ['system', 'light', 'dark']

const STORAGE_KEY = 'bears.theme'

function parseChoice(value: string | null): ThemeChoice {
  return value === 'light' || value === 'dark' ? value : 'system'
}

function readStoredChoice(): ThemeChoice {
  try {
    return parseChoice(localStorage.getItem(STORAGE_KEY))
  } catch {
    return 'system' // storage blocked (privacy mode, disabled site data)
  }
}

function storeChoice(choice: ThemeChoice) {
  try {
    if (choice === 'system') localStorage.removeItem(STORAGE_KEY)
    else localStorage.setItem(STORAGE_KEY, choice)
  } catch {
    // Storage blocked: the choice still applies for this page, it just isn't remembered.
  }
}

function applyChoice(choice: ThemeChoice) {
  const root = document.documentElement
  if (choice === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', choice)
}

// Held in memory rather than re-read from storage each time, so a choice still holds for this
// page when storage is blocked.
let current: ThemeChoice = readStoredChoice()
const listeners = new Set<() => void>()

function update(next: ThemeChoice) {
  current = next
  applyChoice(next)
  listeners.forEach((notify) => notify())
}

function setChoice(next: ThemeChoice) {
  storeChoice(next)
  update(next)
}

// Another tab changed the choice (the `storage` event only fires in the other tabs).
function onStorage(e: StorageEvent) {
  // A null key means that tab cleared all storage.
  if (e.key === STORAGE_KEY || e.key === null) update(parseChoice(e.newValue))
}

function subscribe(notify: () => void) {
  if (listeners.size === 0) window.addEventListener('storage', onStorage)
  listeners.add(notify)
  return () => {
    listeners.delete(notify)
    if (listeners.size === 0) window.removeEventListener('storage', onStorage)
  }
}

/** Current theme choice and a setter that applies it immediately and remembers it. */
export function useThemeChoice(): [ThemeChoice, (choice: ThemeChoice) => void] {
  const choice = useSyncExternalStore(subscribe, () => current)
  return [choice, setChoice]
}
