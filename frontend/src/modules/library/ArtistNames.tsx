import { artistLinks } from './artistLinks'

type Props = {
  display: string | null
  names: string[]
  onArtist: (name: string) => void
}

/** An Artist / Album artist value with each artist a button that filters the table to them. */
export function ArtistNames({ display, names, onArtist }: Props) {
  return (
    <>
      {artistLinks(display, names).map((part, i) =>
        'name' in part ? (
          <button
            key={i}
            type="button"
            title={`Show ${part.name}'s albums`}
            onClick={(e) => {
              e.stopPropagation()
              onArtist(part.name)
            }}
            className="text-left break-words hover:underline"
          >
            {part.name}
          </button>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </>
  )
}
