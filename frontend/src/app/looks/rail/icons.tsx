import type { ReactNode } from 'react'
import type { ModuleKey } from '../../modules'

// Line icons for the rail look only (24px grid, drawn in currentColor).

const PATHS: Record<ModuleKey | 'settings', ReactNode> = {
  discovery: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="m15.5 8.5-2 5-5 2 2-5Z" />
    </>
  ),
  downloader: <path d="M12 4v11m-5-5 5 5 5-5M5 20h14" />,
  importer: <path d="M4 13h4l1.5 2.5h5L16 13h4M4 13l2.5-7h11L20 13v6H4Z" />,
  'tag-editor': (
    <>
      <path d="M3.5 12V3.5H12l8.5 8.5-8.5 8.5Z" />
      <circle cx="8" cy="8" r="1.3" />
    </>
  ),
  'audio-editor': <path d="M4 10v4m4-7v10m4-13v16m4-12v8m4-5v2" />,
  settings: (
    <>
      <path d="M4 7h9m4 0h3M4 17h3m4 0h9" />
      <circle cx="15" cy="7" r="2" />
      <circle cx="9" cy="17" r="2" />
    </>
  ),
}

export function RailIcon({ name, className = 'size-5' }: { name: ModuleKey | 'settings'; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {PATHS[name]}
    </svg>
  )
}
