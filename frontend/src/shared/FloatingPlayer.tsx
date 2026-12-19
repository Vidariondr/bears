import { AudioPlayer } from './AudioPlayer'
import { isPreviewable } from './formats'

export type PreviewTrack = {
  /** Identifies the track: a different key starts the new track from the beginning. */
  key: string
  src: string
  /** The file's name or extension, to tell whether a browser can play it. */
  fileName: string
  title: string | null
  artist: string | null
}

type Props = { track: PreviewTrack; onClose: () => void }

/**
 * The preview player as a small window at the bottom right, above the page: the page keeps it
 * while the user browses (closing a modal or collapsing an album leaves it playing), and `✕`
 * closes it. On phones it sits above the bottom navigation.
 */
export function FloatingPlayer({ track, onClose }: Props) {
  return (
    <section
      aria-label="Preview player"
      className="fixed right-4 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] left-4 z-30 rounded border border-line bg-raised p-3 shadow-lg sm:left-auto sm:w-[26rem] md:bottom-4"
    >
      <div className="mb-2 flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold">
            {track.title ?? <span className="text-muted italic">no title</span>}
          </p>
          {track.artist && <p className="truncate text-xs text-muted">{track.artist}</p>}
        </div>
        <button
          type="button"
          aria-label="Close player"
          title="Close player"
          className="shrink-0 rounded px-1.5 text-muted hover:bg-fg/5 hover:text-fg"
          onClick={onClose}
        >
          ✕
        </button>
      </div>
      <AudioPlayer key={track.key} src={track.src} previewable={isPreviewable(track.fileName)} autoPlay />
    </section>
  )
}
