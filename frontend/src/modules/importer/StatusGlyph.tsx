/** What an Incoming list row's status glyph shows: the Incoming track state, with No match found
 * split out of awaiting review since it needs a search or manual entry rather than a quick look. */
export type RowStatus = 'error' | 'no_match' | 'awaiting_review' | 'matching'

const SHAPE: Record<RowStatus, string> = {
  awaiting_review: 'dot',
  no_match: 'ring',
  error: 'triangle',
  matching: 'arc',
}

/**
 * A status marker that differs in shape as well as color, so the four states stay apart for
 * color-blind users and in either theme: a solid dot (awaiting review), a hollow ring (no match
 * found), a triangle (error) and a turning arc (matching). `data-shape` is for the browser check.
 */
export function StatusGlyph({ status }: { status: RowStatus }) {
  const common = { viewBox: '0 0 10 10', 'aria-hidden': true as const, 'data-shape': SHAPE[status] }
  switch (status) {
    case 'awaiting_review':
      return (
        <svg {...common} className="size-2.5 shrink-0 text-accent">
          <circle cx="5" cy="5" r="4" fill="currentColor" />
        </svg>
      )
    case 'no_match':
      return (
        <svg {...common} className="size-2.5 shrink-0 text-warning">
          <circle cx="5" cy="5" r="3.4" fill="none" stroke="currentColor" strokeWidth="1.6" />
        </svg>
      )
    case 'error':
      return (
        <svg {...common} className="size-2.5 shrink-0 text-danger">
          <path d="M5 .6 9.6 9H.4Z" fill="currentColor" />
        </svg>
      )
    case 'matching':
      return (
        <svg
          {...common}
          className="size-2.5 shrink-0 animate-spin text-muted [animation-duration:1.6s] motion-reduce:animate-none"
        >
          <circle cx="5" cy="5" r="3.6" fill="none" stroke="currentColor" strokeOpacity="0.3" strokeWidth="1.4" />
          <path d="M5 1.4A3.6 3.6 0 0 1 8.6 5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      )
  }
}
