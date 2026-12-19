/** The preview player's volume, remembered app-wide in this browser. */

const VOLUME_KEY = 'bears.volume'
// Where the importer's player kept it before the player was shared: read once as a fallback.
const OLD_IMPORTER_KEY = 'bears.importer.volume'

function parse(stored: string | null | undefined): number | null {
  if (stored == null || stored.trim() === '') return null
  const v = Number(stored)
  return v >= 0 && v <= 1 ? v : null
}

/** The volume to start at, from the stored values (full volume when none is usable). */
export function initialVolume(stored: Record<string, string | null | undefined>): number {
  return parse(stored[VOLUME_KEY]) ?? parse(stored[OLD_IMPORTER_KEY]) ?? 1
}

export function loadVolume(): number {
  try {
    return initialVolume({
      [VOLUME_KEY]: localStorage.getItem(VOLUME_KEY),
      [OLD_IMPORTER_KEY]: localStorage.getItem(OLD_IMPORTER_KEY),
    })
  } catch {
    return 1
  }
}

export function saveVolume(v: number) {
  try {
    localStorage.setItem(VOLUME_KEY, String(v))
  } catch {
    // Private mode or blocked storage: volume just won't be remembered.
  }
}
