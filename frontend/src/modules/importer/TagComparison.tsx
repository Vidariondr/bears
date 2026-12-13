import type { TrackCandidate } from './api'
import { FIELD_MAP } from './tagFields'

/** Current tags in the file next to what accepting `candidate` will write. */
export function TagComparison({
  existingTags,
  candidate,
}: {
  existingTags: Record<string, string | number>
  candidate: TrackCandidate | undefined
}) {
  return (
    <table className="w-full table-fixed text-xs">
      <thead>
        <tr className="text-bear-brown-300">
          <th className="w-24 text-left font-normal">Field</th>
          <th className="text-left font-normal">Current (in file)</th>
          <th className="text-left font-normal">Proposed (on Accept)</th>
        </tr>
      </thead>
      <tbody>
        {FIELD_MAP.map(({ label, candidateKey }) => {
          const current = existingTags[candidateKey] ?? '—'
          const proposedRaw = candidate?.[candidateKey]
          const proposed = proposedRaw != null && proposedRaw !== '' ? String(proposedRaw) : '—'
          const willChange = proposed !== '—' && proposed !== current
          return (
            <tr key={label}>
              <td className="pr-2 text-bear-brown-500 dark:text-bear-brown-300">{label}</td>
              <td className="truncate pr-2">{current}</td>
              <td
                className={`truncate ${willChange ? 'font-semibold text-bear-yellow-700 dark:text-bear-yellow-300' : ''}`}
              >
                {proposed}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
