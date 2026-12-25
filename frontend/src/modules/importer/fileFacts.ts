import { trackLength } from '../../shared/trackLength'
import type { PendingImport } from './api'

/** The single-track band's line under the title: the file's own artist tag, its format and its
 * length, e.g. "Dua Lipa · FLAC · 3:23". */
export function fileFacts(track: Pick<PendingImport, 'source_path' | 'existing_tags' | 'length'>): string {
  const artist = track.existing_tags.artist
  const name = track.source_path.split(/[\\/]/).pop() ?? ''
  const dot = name.lastIndexOf('.')
  const format = dot > 0 ? name.slice(dot + 1).toUpperCase() : null
  return [artist ? String(artist) : 'no artist tag', format, trackLength(track.length)].filter(Boolean).join(' · ')
}
