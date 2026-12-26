import { useCallback, useEffect, useRef, useState, type DragEvent } from 'react'
import { ApiError } from '../../shared/api'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { uploadToImportFolder } from './api'
import { cleanUploadPath, planUpload, progressText, skippedText, type UploadProgress } from './upload'

/** A file picked or dropped, with its path inside the upload (`Album/CD2/01.flac`, or a loose
 * file's own name). */
export type PickedFile = { file: File; path: string; size: number }

type Failure = { name: string; message: string }

const ACCEPT = '.mp3,.flac,.m4a,.ogg,.oga,.opus,.wav,.aiff,.aif,audio/*'

function picked(files: File[], pathOf: (file: File) => string): PickedFile[] {
  return files.flatMap((file) => {
    const path = cleanUploadPath(pathOf(file))
    return path ? [{ file, path, size: file.size }] : []
  })
}

/** Uploads one pick or drop at a time, file by file; Cancel (or leaving the page) aborts the
 * file being sent, and the server deletes its partial copy. Finished files stay. */
export function useUpload(onFileDone: () => void) {
  const [progress, setProgress] = useState<UploadProgress | null>(null)
  const [skipped, setSkipped] = useState<string | null>(null)
  const [failures, setFailures] = useState<Failure[]>([])
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])

  const start = useCallback(
    async (files: PickedFile[]) => {
      if (controller.current) return
      const plan = planUpload(files)
      setSkipped(skippedText(plan.skipped))
      setFailures([])
      if (plan.upload.length === 0) return
      const abort = new AbortController()
      controller.current = abort
      const uploadId = crypto.randomUUID()
      const totalBytes = plan.upload.reduce((sum, f) => sum + f.size, 0)
      let doneBytes = 0
      try {
        for (const [index, item] of plan.upload.entries()) {
          const at = { current: index + 1, total: plan.upload.length, totalBytes }
          setProgress({ ...at, sentBytes: doneBytes })
          try {
            await uploadToImportFolder(
              uploadId,
              item.path,
              item.file,
              (sent) => setProgress({ ...at, sentBytes: doneBytes + Math.min(sent, item.size) }),
              abort.signal,
            )
            onFileDone()
          } catch (err) {
            if (abort.signal.aborted) return
            const name = item.path.split('/').pop() ?? item.path
            setFailures((prev) => [...prev, { name, message: errorDetail(err) }])
            if (err instanceof ApiError && err.status === 507) return // the disk is full: stop
          }
          doneBytes += item.size
        }
      } finally {
        controller.current = null
        setProgress(null)
      }
    },
    [onFileDone],
  )

  const cancel = useCallback(() => controller.current?.abort(), [])
  const dismiss = useCallback(() => {
    setSkipped(null)
    setFailures([])
  }, [])

  return { progress, skipped, failures, start, cancel, dismiss }
}

/** **Upload files**, with **Upload folder** under it. */
export function UploadButton({ disabled, onFiles }: { disabled: boolean; onFiles: (files: PickedFile[]) => void }) {
  const filesInput = useRef<HTMLInputElement>(null)
  const folderInput = useRef<HTMLInputElement>(null)
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    // Not in React's typings; phones without a folder picker just ignore it.
    folderInput.current?.setAttribute('webkitdirectory', '')
  }, [])

  function take(input: HTMLInputElement | null, pathOf: (file: File) => string) {
    if (!input?.files) return
    const files = picked(Array.from(input.files), pathOf)
    input.value = ''
    onFiles(files)
  }

  return (
    <div
      className="relative flex"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setMenuOpen(false)
      }}
      onKeyDown={(e) => {
        if (e.key === 'Escape') setMenuOpen(false)
      }}
    >
      <button
        type="button"
        disabled={disabled}
        onClick={() => filesInput.current?.click()}
        className={`${BUTTON_SECONDARY} rounded-r-none`}
      >
        Upload files
      </button>
      <button
        type="button"
        disabled={disabled}
        aria-label="More ways to upload"
        aria-haspopup="menu"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen((open) => !open)}
        className={`${BUTTON_SECONDARY} -ml-px rounded-l-none`}
      >
        ▾
      </button>
      {menuOpen && (
        <div role="menu" className="absolute top-full right-0 z-30 mt-1 rounded border border-line bg-raised py-1 shadow">
          <button
            type="button"
            role="menuitem"
            autoFocus
            onClick={() => {
              setMenuOpen(false)
              folderInput.current?.click()
            }}
            className="block w-full px-3 py-1 text-left text-xs whitespace-nowrap hover:bg-fg/5"
          >
            Upload folder
          </button>
        </div>
      )}
      <input
        ref={filesInput}
        type="file"
        multiple
        accept={ACCEPT}
        hidden
        aria-label="Audio files to upload"
        onChange={(e) => take(e.currentTarget, (file) => file.name)}
      />
      <input
        ref={folderInput}
        type="file"
        multiple
        hidden
        aria-label="Folder to upload"
        onChange={(e) => take(e.currentTarget, (file) => file.webkitRelativePath || file.name)}
      />
    </div>
  )
}

export function UploadPanel({
  progress,
  skipped,
  failures,
  onCancel,
  onDismiss,
}: {
  progress: UploadProgress | null
  skipped: string | null
  failures: Failure[]
  onCancel: () => void
  onDismiss: () => void
}) {
  if (!progress && !skipped && failures.length === 0) return null
  const percent = progress && progress.totalBytes > 0 ? Math.round((progress.sentBytes / progress.totalBytes) * 100) : 0
  return (
    <div className="space-y-2 rounded border border-line bg-raised p-3 text-sm">
      {progress && (
        <div className="flex flex-wrap items-center gap-3">
          <p role="status" className="min-w-0 flex-1">
            {progressText(progress)}
          </p>
          <button type="button" onClick={onCancel} className={BUTTON_SECONDARY}>
            Cancel
          </button>
          <div
            role="progressbar"
            aria-label="Upload progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
            className="h-2 w-full overflow-hidden rounded bg-line"
          >
            <div className="h-full bg-accent" style={{ width: `${percent}%` }} />
          </div>
        </div>
      )}
      {skipped && <p className="break-words text-muted">{skipped}</p>}
      {failures.map((f, i) => (
        <p key={i} className="break-words text-danger">
          Couldn't upload {f.name}: {f.message}
        </p>
      ))}
      {!progress && (
        <button type="button" onClick={onDismiss} className={BUTTON_SECONDARY}>
          Dismiss
        </button>
      )}
    </div>
  )
}

/** The files of a drop, folders walked with their paths (`Album/CD2/01.flac`). */
export async function droppedFiles(transfer: DataTransfer): Promise<PickedFile[]> {
  const entries = Array.from(transfer.items)
    .map((item) => item.webkitGetAsEntry?.())
    .filter((entry): entry is FileSystemEntry => !!entry)
  if (entries.length === 0) return picked(Array.from(transfer.files), (file) => file.name)
  const found: { file: File; path: string }[] = []
  async function walk(entry: FileSystemEntry): Promise<void> {
    if (entry.isFile) {
      const file = await new Promise<File>((resolve, reject) => (entry as FileSystemFileEntry).file(resolve, reject))
      found.push({ file, path: entry.fullPath })
    } else if (entry.isDirectory) {
      const reader = (entry as FileSystemDirectoryEntry).createReader()
      // readEntries hands out a folder's entries in batches, until an empty one.
      for (;;) {
        const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject))
        if (batch.length === 0) break
        for (const child of batch) await walk(child)
      }
    }
  }
  for (const entry of entries) await walk(entry)
  const byFile = new Map(found.map((f) => [f.file, f.path]))
  return picked(
    found.map((f) => f.file),
    (file) => byFile.get(file) ?? file.name,
  )
}

/** Drag-over state for a drop target: `over` while files are dragged over it. */
export function useFileDrop(onDrop: (transfer: DataTransfer) => void) {
  const [over, setOver] = useState(false)
  const depth = useRef(0)
  const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer.types).includes('Files')
  return {
    over,
    handlers: {
      onDragEnter(e: DragEvent) {
        if (!hasFiles(e)) return
        e.preventDefault()
        depth.current += 1
        setOver(true)
      },
      onDragOver(e: DragEvent) {
        if (!hasFiles(e)) return
        e.preventDefault()
        e.dataTransfer.dropEffect = 'copy'
      },
      onDragLeave(e: DragEvent) {
        if (!hasFiles(e)) return
        depth.current = Math.max(0, depth.current - 1)
        if (depth.current === 0) setOver(false)
      },
      onDrop(e: DragEvent) {
        if (!hasFiles(e)) return
        e.preventDefault()
        depth.current = 0
        setOver(false)
        onDrop(e.dataTransfer)
      },
    },
  }
}
