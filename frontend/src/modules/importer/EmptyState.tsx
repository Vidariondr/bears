import { BearMark } from '../../shared/BearMark'

/** Shown when nothing is waiting for review: the bear mark, so an empty importer reads as
 * "all done" rather than broken. */
export function EmptyState({ hint }: { hint: string }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded border border-dashed border-line px-6 py-12 text-center">
      <BearMark className="size-14" />
      <p className="font-semibold">Nothing waiting for review.</p>
      <p className="max-w-sm text-sm text-muted">{hint}</p>
    </div>
  )
}
