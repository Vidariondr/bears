import { THEME_CHOICES, type ThemeChoice, useThemeChoice } from './theme'

const LABELS: Record<ThemeChoice, string> = { system: 'System', light: 'Light', dark: 'Dark' }

/** System / Light / Dark segmented control; self-contained so the app shell can place it anywhere. */
export function ThemeToggle({ className = '' }: { className?: string }) {
  const [choice, setChoice] = useThemeChoice()
  return (
    <div
      role="group"
      aria-label="Theme"
      className={`inline-flex rounded border border-line p-0.5 text-xs ${className}`}
    >
      {THEME_CHOICES.map((c) => (
        <button
          key={c}
          type="button"
          aria-pressed={choice === c}
          onClick={() => setChoice(c)}
          className={`rounded-sm px-2 py-0.5 ${
            choice === c ? 'bg-accent font-semibold text-accent-fg' : 'text-muted hover:text-fg'
          }`}
        >
          {LABELS[c]}
        </button>
      ))}
    </div>
  )
}
