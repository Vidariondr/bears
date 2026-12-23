/** The waveform's data: the server's peaks (`GET /api/audio-editor/tracks/{id}/peaks`), min, max
 * pairs of signed bytes at a fixed rate, and how to draw them at a given width. */

export const PEAKS_PER_SECOND = 100

// A hair under one pair, so that 0.02 s * 100 (2.0000000000000004) still lands on pair 2.
const EPSILON = 1e-6

/** Min, max per canvas column over track time [from, to), scaled to ±1: `width * 2` values, the
 * lowest min and highest max of the pairs under each column. A column narrower than one pair
 * repeats that pair; a column past the end of the audio is flat (0, 0). */
export function columns(peaks: Int8Array, from: number, to: number, width: number): Float32Array {
  const out = new Float32Array(Math.max(0, width) * 2)
  const count = Math.floor(peaks.length / 2)
  const span = to - from
  for (let x = 0; x < width; x++) {
    const a = Math.floor((from + (span * x) / width) * PEAKS_PER_SECOND + EPSILON)
    const b = Math.min(
      count,
      Math.max(a + 1, Math.ceil((from + (span * (x + 1)) / width) * PEAKS_PER_SECOND - EPSILON)),
    )
    if (a < 0 || a >= count) continue
    let lo = 127
    let hi = -127
    for (let i = a; i < b; i++) {
      lo = Math.min(lo, peaks[i * 2])
      hi = Math.max(hi, peaks[i * 2 + 1])
    }
    out[x * 2] = Math.max(-1, lo / 127)
    out[x * 2 + 1] = Math.min(1, hi / 127)
  }
  return out
}

/** Fetches a track's peaks; the API helper only speaks JSON, so this reads the bytes itself. */
export async function fetchPeaks(trackId: number, signal?: AbortSignal): Promise<Int8Array> {
  // A Trim changes them under the same URL.
  const response = await fetch(`/api/audio-editor/tracks/${trackId}/peaks`, { signal, cache: 'no-store' })
  if (!response.ok) throw new Error(`Couldn't load the waveform (${response.status}).`)
  return new Int8Array(await response.arrayBuffer())
}
