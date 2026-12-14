import { useState } from 'react'

/**
 * The per-browser theme choice. "system" follows the OS (no attribute on <html>); "light" and
 * "dark" set `data-theme` on <html>, which index.css turns into a forced `color-scheme`.
 *
 * Stored in localStorage, not the server settings, so each browser keeps its own. The inline
 * script in index.html applies the stored choice before first paint and must stay in sync with
 * STORAGE_KEY and the attribute handling here.
 */
export type ThemeChoice = 'system' | 'light' | 'dark'

export const THEME_CHOICES: readonly ThemeChoice[] = ['system', 'light', 'dark']

const STORAGE_KEY = 'bears.theme'

function readStoredChoice(): ThemeChoice {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value === 'light' || value === 'dark' ? value : 'system'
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

/** Current theme choice and a setter that applies it immediately and remembers it. */
export function useThemeChoice(): [ThemeChoice, (choice: ThemeChoice) => void] {
  const [choice, setChoiceState] = useState(readStoredChoice)
  function setChoice(next: ThemeChoice) {
    applyChoice(next)
    storeChoice(next)
    setChoiceState(next)
  }
  return [choice, setChoice]
}
