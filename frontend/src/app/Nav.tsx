import { NavLink } from 'react-router'
import { MODULES } from './modules'

export function Nav() {
  return (
    <nav className="flex gap-1 border-b border-line bg-raised px-4">
      {MODULES.map((m) => (
        <NavLink
          key={m.key}
          to={m.path}
          className={({ isActive }) =>
            `px-3 py-2 text-sm font-medium ${
              isActive
                ? 'border-b-2 border-accent text-fg'
                : 'text-muted hover:text-fg'
            }`
          }
        >
          {m.label}
        </NavLink>
      ))}
    </nav>
  )
}
