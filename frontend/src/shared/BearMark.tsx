// The Bears logo: a brown bear head wearing yellow headphones. Its colors are fixed (not
// theme tokens) so it reads the same on light and dark backgrounds.
// Keep in sync with public/bear-mark.svg, the favicon.
export function BearMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={className}>
      <circle cx="7.5" cy="8" r="4" fill="#8b5a2b" />
      <circle cx="24.5" cy="8" r="4" fill="#8b5a2b" />
      <circle cx="7.5" cy="8" r="2" fill="#5a3618" />
      <circle cx="24.5" cy="8" r="2" fill="#5a3618" />
      <ellipse cx="16" cy="19" rx="10.5" ry="10" fill="#8b5a2b" />
      <path
        d="M4 18a12 12 0 0 1 24 0"
        fill="none"
        stroke="#f2b705"
        strokeWidth="3.2"
        strokeLinecap="round"
      />
      <ellipse cx="16" cy="23" rx="5" ry="4" fill="#d9a66b" />
      <ellipse cx="16" cy="21.2" rx="2.1" ry="1.5" fill="#2b170a" />
      <circle cx="11.8" cy="16.5" r="1.4" fill="#2b170a" />
      <circle cx="20.2" cy="16.5" r="1.4" fill="#2b170a" />
      <rect x="1.5" y="14" width="6" height="11" rx="3" fill="#f2b705" />
      <rect x="24.5" y="14" width="6" height="11" rx="3" fill="#f2b705" />
    </svg>
  )
}
