/** An album's release comment ("Streaming release"), shown after its name wherever an album is
 * named by its title: in brackets, muted, normal weight, at the name's size. Nothing when the
 * album has none. */
export function AlbumComment({ comment }: { comment?: string | null }) {
  const text = comment?.trim()
  if (!text) return null
  return <span className="font-normal text-muted"> ({text})</span>
}
