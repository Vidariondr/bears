import { Link } from 'react-router'
import { BearMark } from '../shared/BearMark'

/** The bear mark and the app name, linking home. */
export function Brand({ className = '', markClassName = 'size-7', hideName = false }: {
  className?: string
  markClassName?: string
  hideName?: boolean
}) {
  return (
    <Link to="/" className={`flex shrink-0 items-center gap-2 text-fg ${className}`}>
      <BearMark className={markClassName} />
      <span className={hideName ? 'sr-only' : 'font-semibold tracking-tight'}>Bears</span>
    </Link>
  )
}
