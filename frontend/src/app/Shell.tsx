import type { ReactNode } from 'react'
import { NavLink } from 'react-router'
import { useNeedsYouCount } from '../modules/downloader/needsYou'
import { badgeText } from '../modules/downloader/requestText'
import { useEnabledModules } from '../shared/modules'
import { ThemeToggle } from '../shared/ThemeToggle'
import { ToastProvider } from '../shared/Toast'
import { Brand } from './Brand'
import { enabledModules, type ModuleKey } from './modules'
import { NavIcon } from './NavIcon'

// The app frame: a narrow left rail of icons with small labels, giving the page nearly the whole width.
// On a phone the rail becomes a bottom tab bar (thumb reach) and a slim top bar keeps the mark and
// the theme control.

type Item = { key: ModuleKey | 'settings'; label: string; path: string }

// Cross-cutting, not a content module (never disabled): the rail keeps it apart, at the bottom.
const SETTINGS: Item = { key: 'settings', label: 'Settings', path: '/settings' }

function RailLink({ item, compact, badge = 0 }: { item: Item; compact?: boolean; badge?: number }) {
  const label = badge > 0 ? `${item.label}, ${badge} waiting for you` : undefined
  return (
    <NavLink
      to={item.path}
      aria-label={label}
      className={({ isActive }) =>
        `group flex flex-col items-center gap-0.5 rounded text-center leading-tight ${
          compact ? 'min-w-0 flex-1 px-0.5 py-1 text-[0.625rem]' : 'w-full px-0.5 py-1 text-[0.6875rem]'
        } ${isActive ? 'font-semibold text-fg' : 'text-muted hover:text-fg'}`
      }
    >
      {({ isActive }) => (
        <>
          <span
            className={`relative flex h-7 w-10 items-center justify-center rounded-full ${
              isActive ? 'bg-accent text-accent-fg' : 'group-hover:bg-fg/5'
            }`}
          >
            <NavIcon name={item.key} />
            {badge > 0 && (
              <span
                aria-hidden="true"
                className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-fg px-1 text-[0.625rem] font-semibold leading-none text-surface"
              >
                {badgeText(badge)}
              </span>
            )}
          </span>
          {/* Two-word labels wrap rather than truncate ("Audio / Editor"). */}
          <span className="max-w-full break-words">{item.label}</span>
        </>
      )}
    </NavLink>
  )
}

export function Shell({ children }: { children: ReactNode }) {
  const enabled = useEnabledModules()
  // A disabled module has no nav entry; none show until Bears has said which are enabled.
  const modules: Item[] = enabledModules(enabled)
  const needsYou = useNeedsYouCount(enabled?.downloader ?? false)
  const badge = (key: Item['key']) => (key === 'downloader' ? needsYou : 0)
  return (
    <ToastProvider>
      <div className="min-h-screen md:grid md:grid-cols-[5.25rem_minmax(0,1fr)]">
        <aside className="sticky top-0 hidden h-screen flex-col items-center gap-5 border-r border-line bg-raised px-1.5 py-4 md:flex">
          <Brand hideName markClassName="size-8" />
          <nav aria-label="Modules" className="flex w-full flex-col gap-2">
            {modules.map((item) => (
              <RailLink key={item.key} item={item} badge={badge(item.key)} />
            ))}
          </nav>
          <div className="mt-auto flex w-full flex-col items-center gap-3">
            <RailLink item={SETTINGS} />
            <ThemeToggle variant="icons" vertical />
          </div>
        </aside>

        <header className="flex items-center justify-between border-b border-line bg-raised px-4 py-2 md:hidden">
          <Brand />
          <ThemeToggle variant="icons" />
        </header>

        <main className="mx-auto w-full max-w-7xl min-w-0 p-4 pb-24 md:p-7">{children}</main>

        <nav
          aria-label="Sections"
          className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-raised px-1 pt-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] md:hidden"
        >
          {[...modules, SETTINGS].map((item) => (
            <RailLink key={item.key} item={item} compact badge={badge(item.key)} />
          ))}
        </nav>
      </div>
    </ToastProvider>
  )
}
