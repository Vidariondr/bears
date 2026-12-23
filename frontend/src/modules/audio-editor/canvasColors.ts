import { useEffect, useState } from 'react'
import { useThemeChoice } from '../../shared/theme'

/** A colour token's current value (`--color-<token>` in index.css), for drawing on a canvas:
 * read off a probe element, since the tokens are `light-dark()` pairs. */
export function tokenColor(token: string): string {
  const probe = document.createElement('span')
  probe.style.color = `var(--color-${token})`
  document.body.appendChild(probe)
  const value = getComputedStyle(probe).color
  probe.remove()
  return value
}

/** Changes whenever the page's colours may have: the theme choice, or the OS scheme while the
 * choice is "system". A canvas redraws on it. */
export function useThemeKey(): string {
  const [choice] = useThemeChoice()
  const [systemDark, setSystemDark] = useState(() => matchMedia('(prefers-color-scheme: dark)').matches)
  useEffect(() => {
    const query = matchMedia('(prefers-color-scheme: dark)')
    const onChange = () => setSystemDark(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])
  return `${choice}:${systemDark ? 'dark' : 'light'}`
}
