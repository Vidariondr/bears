import { describe, expect, it } from 'vitest'
import { deleteQuestion, fileSize } from './leftoverText'

const folder = (path: string, files: string[], empty: string[] = []) => ({
  path,
  files: files.map((name) => ({ name, size: 1 })),
  empty_folders: empty,
})

describe('fileSize', () => {
  it('shows bytes, then KB and MB', () => {
    expect(fileSize(812)).toBe('812 B')
    expect(fileSize(1500)).toBe('1.5 KB')
    expect(fileSize(14_200)).toBe('14 KB')
    expect(fileSize(3_240_000)).toBe('3.2 MB')
  })
})

describe('deleteQuestion', () => {
  it('names how many folders and files go', () => {
    expect(deleteQuestion([folder('A', ['cover.jpg']), folder('B', ['cover.jpg', 'cover.2.jpg'])])).toBe(
      'Delete 2 folders and 3 files?',
    )
  })

  it('leaves out the files when the folders are empty', () => {
    expect(deleteQuestion([folder('A', [], ['Disc 2'])])).toBe('Delete 1 folder?')
  })

  it('says one file in the singular', () => {
    expect(deleteQuestion([folder('A', ['cover.jpg'])])).toBe('Delete 1 folder and 1 file?')
  })
})
