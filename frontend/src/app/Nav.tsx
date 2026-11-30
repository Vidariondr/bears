import { NavLink } from 'react-router'
import { MODULES } from './modules'

export function Nav() {
  return (
    <nav className="flex gap-1 border-b border-bear-brown-500 bg-bear-brown-700 px-4">
      {MODULES.map((m) => (
        <NavLink
          key={m.key}
          to={m.path}
          className={({ isActive }) =>
            `px-3 py-2 text-sm font-medium ${
              isActive
                ? 'border-b-2 border-bear-yellow-500 text-bear-yellow-300'
                : 'text-bear-brown-100 hover:text-bear-yellow-100'
            }`
          }
        >
          {m.label}
        </NavLink>
      ))}
    </nav>
  )
}
