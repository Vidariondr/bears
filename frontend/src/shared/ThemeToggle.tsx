import type { ReactNode } from 'react'
import { THEME_CHOICES, type ThemeChoice, useThemeChoice } from './theme'

const LABELS: Record<ThemeChoice, string> = { system: 'System', light: 'Light', dark: 'Dark' }

const ICONS: Record<ThemeChoice, ReactNode> = {
  system: (
    <>
      <rect x="3" y="4" width="18" height="12" rx="1.5" />
      <path d="M9 20h6M12 16v4" />
    </>
  ),
  light: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" />
    </>
  ),
  dark: <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />,
}

type Props = {
  className?: string
  /** `labels` spells out System/Light/Dark; `icons` shows a monitor/sun/moon (label kept for
   * screen readers and as a tooltip) for tight spots like a slim bar or an icon rail. */
  variant?: 'labels' | 'icons'
  /** Stack the options vertically (for a narrow rail). */
  vertical?: boolean
}

/** System / Light / Dark segmented control; self-contained so the app shell can place it anywhere. */
export function ThemeToggle({ className = '', variant = 'labels', vertical = false }: Props) {
  const [choice, setChoice] = useThemeChoice()
  return (
    <div
      role="group"
      aria-label="Theme"
      className={`inline-flex rounded border border-line p-0.5 text-xs ${vertical ? 'flex-col' : ''} ${className}`}
    >
      {THEME_CHOICES.map((c) => (
        <button
          key={c}
          type="button"
          aria-pressed={choice === c}
          title={variant === 'icons' ? LABELS[c] : undefined}
          onClick={() => setChoice(c)}
          className={`rounded-sm ${variant === 'icons' ? 'p-1' : 'px-2 py-0.5'} ${
            choice === c ? 'bg-accent font-semibold text-accent-fg' : 'text-muted hover:text-fg'
          }`}
        >
          {variant === 'icons' ? (
            <>
              <svg
                viewBox="0 0 24 24"
                aria-hidden="true"
                className="size-3.5"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                {ICONS[c]}
              </svg>
              <span className="sr-only">{LABELS[c]}</span>
            </>
          ) : (
            LABELS[c]
          )}
        </button>
      ))}
    </div>
  )
}
