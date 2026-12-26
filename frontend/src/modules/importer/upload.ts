/** Uploading files from the browser into the import folder: what goes up, and the panel's text.
 * The server checks the same rules again (`bears.modules.importer.uploads`). */

// bears.core.tags.AUDIO_EXTENSIONS
const AUDIO_EXTENSIONS = ['.mp3', '.flac', '.m4a', '.ogg', '.oga', '.opus', '.wav', '.aiff', '.aif']
const COVER_STEMS = ['cover', 'folder', 'front']
const COVER_EXTENSIONS = ['.jpg', '.jpeg', '.png']

/** A path inside the upload with `/` between its parts (no leading slash, empty or `.` parts),
 * or null when it has none or climbs out with `..`. */
export function cleanUploadPath(path: string): string | null {
  const parts = path.replaceAll('\\', '/').split('/').filter((part) => part !== '' && part !== '.')
  if (parts.length === 0 || parts.includes('..')) return null
  return parts.join('/')
}

function extension(name: string): string {
  const dot = name.lastIndexOf('.')
  return dot > 0 ? name.slice(dot).toLowerCase() : ''
}

function uploadable(path: string): boolean {
  const parts = path.split('/')
  const name = parts[parts.length - 1]
  if (name.startsWith('.')) return false
  const ext = extension(name)
  if (AUDIO_EXTENSIONS.includes(ext)) return true
  const stem = name.slice(0, name.length - ext.length).toLowerCase()
  return parts.length > 1 && COVER_STEMS.includes(stem) && COVER_EXTENSIONS.includes(ext)
}

export type Planned<F> = F & { path: string; size: number }

/** Splits what was picked or dropped into what goes up (audio, and a folder's cover image) and
 * the names of what's skipped. Paths are cleaned already. */
export function planUpload<F extends { path: string; size: number }>(
  files: F[],
): { upload: Planned<F>[]; skipped: string[] } {
  const upload: Planned<F>[] = []
  const skipped: string[] = []
  for (const file of files) {
    if (uploadable(file.path)) upload.push(file)
    else skipped.push(file.path.split('/').pop() ?? file.path)
  }
  return { upload, skipped }
}

export function skippedText(skipped: string[]): string | null {
  if (skipped.length === 0) return null
  const files = skipped.length === 1 ? "1 file that isn't" : `${skipped.length} files that aren't`
  return `Skipped ${files} audio: ${skipped.join(', ')}`
}

function megabytes(bytes: number, tenths: boolean): string {
  const mb = bytes / 1_000_000
  return tenths ? mb.toFixed(1) : String(Math.round(mb))
}

export type UploadProgress = {
  /** The file being sent, counting from 1. */
  current: number
  total: number
  sentBytes: number
  totalBytes: number
}

export function progressText({ current, total, sentBytes, totalBytes }: UploadProgress): string {
  const tenths = totalBytes < 10_000_000
  const files = total === 1 ? 'file' : 'files'
  return `Uploading ${current} of ${total} ${files} · ${megabytes(sentBytes, tenths)} of ${megabytes(totalBytes, tenths)} MB`
}
