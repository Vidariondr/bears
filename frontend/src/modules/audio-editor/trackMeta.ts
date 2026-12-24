import type { EditorTrack } from './api'

/** "FLAC · 912 kbps": the editor header's line about the file. */
export function trackMeta(track: Pick<EditorTrack, 'format' | 'bitrate'>): string {
  const format = track.format.toUpperCase()
  return track.bitrate ? `${format} · ${Math.round(track.bitrate / 1000)} kbps` : format
}
