/**
 * Looks to compare (ui-rework ticket 05): the same app in 2–3 shells that differ only in
 * navigation, spacing density and font. Picked with `?look=<name>`; the choice is remembered in
 * this browser so it survives navigation and reloads without the parameter.
 *
 * Temporary: once the user picks one, ticket 06 deletes the others, this switch and the
 * `data-look` attribute. Each look lives in its own folder next to this file (a Shell component +
 * a look.css with its font, spacing and type overrides), so removing one is deleting its folder
 * and its line in `./index.ts`.
 */
export const LOOKS = ['console', 'crate', 'rail'] as const
export type Look = (typeof LOOKS)[number]

export const DEFAULT_LOOK: Look = 'console'

const STORAGE_KEY = 'bears.look'

function isLook(value: string | null): value is Look {
  return (LOOKS as readonly string[]).includes(value ?? '')
}

/** `?look=` wins, then the remembered look, then the default. Unknown names are ignored. */
export function resolveLook(param: string | null, stored: string | null): Look {
  if (isLook(param)) return param
  if (isLook(stored)) return stored
  return DEFAULT_LOOK
}

/** Reads the look for this page load, remembers it and marks <html data-look> for look.css. */
export function initLook(): Look {
  let stored: string | null = null
  try {
    stored = localStorage.getItem(STORAGE_KEY)
  } catch {
    // Storage blocked: fall back to the parameter or the default.
  }
  const look = resolveLook(new URLSearchParams(window.location.search).get('look'), stored)
  try {
    localStorage.setItem(STORAGE_KEY, look)
  } catch {
    // Not remembered, but still applied for this page.
  }
  document.documentElement.dataset.look = look
  return look
}
