import type { AudioFacts, Replacement } from './api'

/** "Replaces Doolittle track 1 (your Library)": the Library track a Redownload replaces. */
export function replacementText(r: Replacement): string {
  const what = r.album
    ? r.track != null
      ? `${r.album} track ${r.track}`
      : r.album
    : r.track != null
      ? `track ${r.track}`
      : 'the track'
  return `Replaces ${what} (your Library)`
}

function length(seconds: number): string {
  const total = Math.round(seconds)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

function facts(a: AudioFacts): string {
  return [
    a.format.toUpperCase(),
    a.bitrate ? `${Math.round(a.bitrate / 1000)} kbps` : null,
    a.length != null ? length(a.length) : null,
  ]
    .filter(Boolean)
    .join(' ')
}

/** "MP3 128 kbps 2:52 → FLAC 912 kbps 2:53": the Library track's audio against the new file's. */
export function audioChange(r: Replacement): string {
  return `${facts(r.old)} → ${facts(r.new)}`
}
