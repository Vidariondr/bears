import type { LeftoverFolder } from './api'

function plural(n: number, word: string): string {
  return `${n.toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`
}

/** A file's size the way a file manager shows it: "812 B", "14 KB", "3.2 MB". */
export function fileSize(bytes: number): string {
  if (bytes < 1000) return `${bytes} B`
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1000
  let unit = 0
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000
    unit += 1
  }
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`
}

/** The Delete confirmation's question: how many folders and files go. */
export function deleteQuestion(folders: LeftoverFolder[]): string {
  const files = folders.reduce((n, f) => n + f.files.length, 0)
  const what = files ? `${plural(folders.length, 'folder')} and ${plural(files, 'file')}` : plural(folders.length, 'folder')
  return `Delete ${what}?`
}

/** What a Dismiss says it did. */
export function dismissedText(count: number): string {
  const [they, them] = count === 1 ? ['it stays', 'it'] : ['they stay', 'them']
  return `Dismissed ${plural(count, 'folder')}: ${they} off the list until you bring ${them} back.`
}
