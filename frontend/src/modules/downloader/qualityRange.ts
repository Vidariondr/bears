import type { QualityChoice } from './api'

/** Why a quality range can't be saved, or null when it can. `scale` is best first; the floor
 * may equal the ceiling but can't be better than it. Same rule (and words) as the backend's. */
export function qualityRangeProblem(
  scale: QualityChoice[],
  floor: string,
  ceiling: string,
): string | null {
  const ids = scale.map((choice) => choice.id)
  if (!ids.includes(floor) || !ids.includes(ceiling)) return "That quality isn't one of the choices."
  if (ids.indexOf(floor) < ids.indexOf(ceiling)) {
    return "The lowest quality can't be better than the highest quality."
  }
  return null
}
