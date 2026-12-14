import type { ReactNode } from 'react'
import { NavLink } from 'react-router'
import { ThemeToggle } from '../../../shared/ThemeToggle'
import { Brand } from '../../Brand'
import { MODULES } from '../../modules'
import './look.css'

// "crate": one slim top bar and the tightest spacing, so the most rows fit on screen. On a phone
// the module tabs drop to a second row that scrolls sideways on its own if it ever overflows.

const tab = ({ isActive }: { isActive: boolean }) =>
  `flex shrink-0 items-center border-b-2 px-2.5 text-sm whitespace-nowrap focus-visible:-outline-offset-2 ${
    isActive ? 'border-accent font-medium text-fg' : 'border-transparent text-muted hover:text-fg'
  }`

function Tabs({ className }: { className: string }) {
  return (
    <nav aria-label="Modules" className={`flex items-stretch overflow-x-auto ${className}`}>
      {MODULES.map((m) => (
        <NavLink key={m.key} to={m.path} className={tab}>
          {m.label}
        </NavLink>
      ))}
    </nav>
  )
}

export function CrateShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-raised">
        <div className="mx-auto flex h-11 max-w-7xl items-stretch gap-5 px-4">
          <Brand markClassName="size-6" className="text-sm" />
          <Tabs className="hidden md:flex" />
          <div className="ml-auto flex items-center gap-3">
            <ThemeToggle variant="icons" />
            {/* Cross-cutting, not a content module: kept apart from the module tabs on purpose. */}
            <NavLink
              to="/settings"
              className={({ isActive }) => `text-sm ${isActive ? 'font-medium text-fg' : 'text-muted hover:text-fg'}`}
            >
              Settings
            </NavLink>
          </div>
        </div>
        <Tabs className="h-9 border-t border-line px-2 md:hidden" />
      </header>
      <main className="mx-auto w-full max-w-7xl min-w-0 p-4 md:px-4 md:py-5">{children}</main>
    </div>
  )
}
