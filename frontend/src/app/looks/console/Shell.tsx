import { type ReactNode, useState } from 'react'
import { NavLink } from 'react-router'
import { ThemeToggle } from '../../../shared/ThemeToggle'
import { Brand } from '../../Brand'
import { MODULES } from '../../modules'
import './look.css'

// "console": a labelled left sidebar, like a DAW's browser panel. On a phone it folds into a
// top bar with a Menu button that drops the same list down.

const item = ({ isActive }: { isActive: boolean }) =>
  `block rounded px-3 py-1.5 text-sm focus-visible:-outline-offset-2 ${
    isActive
      ? 'bg-fg/[0.07] font-medium text-fg shadow-[inset_3px_0_0_var(--color-accent)]'
      : 'text-muted hover:bg-fg/5 hover:text-fg'
  }`

function Links({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <>
      <nav aria-label="Modules" className="flex flex-col gap-0.5">
        {MODULES.map((m) => (
          <NavLink key={m.key} to={m.path} className={item} onClick={onNavigate}>
            {m.label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto flex flex-col gap-3 border-t border-line pt-3">
        {/* Cross-cutting, not a content module: kept apart from the module list on purpose. */}
        <NavLink to="/settings" className={item} onClick={onNavigate}>
          Settings
        </NavLink>
        <ThemeToggle className="self-start" />
      </div>
    </>
  )
}

export function ConsoleShell({ children }: { children: ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false)
  return (
    <div className="min-h-screen md:grid md:grid-cols-[13rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-screen flex-col gap-6 border-r border-line bg-raised px-3 py-4 md:flex">
        <Brand className="px-3" />
        <Links />
      </aside>

      <header className="border-b border-line bg-raised md:hidden">
        <div className="flex items-center justify-between px-4 py-2">
          <Brand />
          <button
            type="button"
            aria-expanded={menuOpen}
            aria-controls="console-menu"
            onClick={() => setMenuOpen((open) => !open)}
            className="rounded border border-line px-3 py-1 text-sm"
          >
            Menu
          </button>
        </div>
        {menuOpen && (
          <div id="console-menu" className="flex flex-col gap-3 px-3 pb-4">
            <Links onNavigate={() => setMenuOpen(false)} />
          </div>
        )}
      </header>

      <main className="mx-auto w-full max-w-7xl min-w-0 p-4 md:p-6">{children}</main>
    </div>
  )
}
