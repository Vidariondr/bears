import { useRef, useState, type DragEvent, type FormEvent } from 'react'
import { BUTTON_SECONDARY, INPUT } from './controls'
import { MAX_COVER_MB, type LinkPick } from './covers'

type Props = {
  /** Which of this component's actions is running ('upload' | 'link'), if any. */
  busyKey: string | null
  disabled: boolean
  onUpload: (file: File) => void
  onLink: (pick: LinkPick) => void
}

/**
 * A Change cover modal's own-image picks: an upload drop zone (or click to browse) and a box for
 * an image link. The server checks either is a JPEG or PNG within the size cap; a refusal shows
 * in the modal's error line.
 */
export function CoverUploadOrLink({ busyKey, disabled, onUpload, onLink }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [link, setLink] = useState('')

  function upload(file: File | undefined) {
    if (!file || disabled) return
    onUpload(file)
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    upload(event.dataTransfer.files[0])
  }

  function onLinkSubmit(event: FormEvent) {
    event.preventDefault()
    const url = link.trim()
    if (!url || disabled) return
    onLink({ kind: 'url', url, source: 'url' })
  }

  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <div
        onDragOver={(event) => {
          event.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        data-dragging={dragging || undefined}
        className="flex flex-col items-center justify-center gap-1 rounded border border-dashed border-line p-3 text-center data-dragging:border-accent data-dragging:bg-accent/10"
      >
        <span className="text-sm font-semibold">{busyKey === 'upload' ? 'Checking…' : 'Upload an image'}</span>
        <span className="text-xs text-muted">Drop a JPEG or PNG here, up to {MAX_COVER_MB} MB</span>
        <button
          type="button"
          disabled={disabled}
          onClick={() => inputRef.current?.click()}
          className={BUTTON_SECONDARY}
        >
          Choose file…
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png"
          aria-label="Cover image file"
          className="hidden"
          onChange={(event) => {
            upload(event.target.files?.[0])
            // Let the same file be picked again after a refusal.
            event.target.value = ''
          }}
        />
      </div>
      <form onSubmit={onLinkSubmit} className="flex flex-col justify-center gap-1 rounded border border-line p-3">
        <label htmlFor="cover-link" className="text-sm font-semibold">
          Image link
        </label>
        <span className="text-xs text-muted">A link to a JPEG or PNG</span>
        <div className="flex gap-1">
          <input
            id="cover-link"
            type="url"
            placeholder="https://…"
            value={link}
            onChange={(event) => setLink(event.target.value)}
            className={`${INPUT} min-w-0 flex-1`}
          />
          <button type="submit" disabled={disabled || !link.trim()} className={BUTTON_SECONDARY}>
            {busyKey === 'link' ? 'Checking…' : 'Use link'}
          </button>
        </div>
      </form>
    </div>
  )
}
