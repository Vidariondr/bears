import { describe, expect, it } from 'vitest'
import { cleanUploadPath, planUpload, progressText, skippedText } from './upload'

describe('cleanUploadPath', () => {
  it('keeps a plain relative path', () => {
    expect(cleanUploadPath('Doolittle/CD2/01 Wave.flac')).toBe('Doolittle/CD2/01 Wave.flac')
  })

  it("drops a dropped folder's leading slash, empty and dot parts", () => {
    expect(cleanUploadPath('/Doolittle//./01 Debaser.flac')).toBe('Doolittle/01 Debaser.flac')
  })

  it('turns backslashes into slashes', () => {
    expect(cleanUploadPath('Doolittle\\01 Debaser.flac')).toBe('Doolittle/01 Debaser.flac')
  })

  it('refuses a path that climbs out', () => {
    expect(cleanUploadPath('Doolittle/../../escape.flac')).toBeNull()
    expect(cleanUploadPath('')).toBeNull()
  })
})

describe('planUpload', () => {
  const file = (path: string, size = 10) => ({ path, size })

  it('keeps audio files and skips the rest by name', () => {
    const plan = planUpload([file('01.flac'), file('booklet.pdf'), file('02.MP3'), file('rip.log')])
    expect(plan.upload.map((f) => f.path)).toEqual(['01.flac', '02.MP3'])
    expect(plan.skipped).toEqual(['booklet.pdf', 'rip.log'])
  })

  it("keeps a folder's cover image, but not a loose one or another image", () => {
    const plan = planUpload([
      file('Album/01.flac'),
      file('Album/Cover.JPG'),
      file('Album/folder.png'),
      file('Album/front.jpeg'),
      file('Album/back.jpg'),
      file('cover.jpg'),
    ])
    expect(plan.upload.map((f) => f.path)).toEqual([
      'Album/01.flac',
      'Album/Cover.JPG',
      'Album/folder.png',
      'Album/front.jpeg',
    ])
    expect(plan.skipped).toEqual(['back.jpg', 'cover.jpg'])
  })

  it("skips hidden files such as macOS's ._ copies", () => {
    const plan = planUpload([file('Album/._01.flac'), file('Album/01.flac'), file('.DS_Store')])
    expect(plan.upload.map((f) => f.path)).toEqual(['Album/01.flac'])
    expect(plan.skipped).toEqual(['._01.flac', '.DS_Store'])
  })
})

describe('skippedText', () => {
  it('lists what was skipped', () => {
    expect(skippedText(['booklet.pdf', 'rip.log', 'info.nfo'])).toBe(
      "Skipped 3 files that aren't audio: booklet.pdf, rip.log, info.nfo",
    )
    expect(skippedText(['booklet.pdf'])).toBe("Skipped 1 file that isn't audio: booklet.pdf")
    expect(skippedText([])).toBeNull()
  })
})

describe('progressText', () => {
  it('counts the file being sent and the megabytes', () => {
    expect(progressText({ current: 4, total: 12, sentBytes: 180_000_000, totalBytes: 420_000_000 })).toBe(
      'Uploading 4 of 12 files · 180 of 420 MB',
    )
  })

  it('shows a tenth of a megabyte for small uploads, and one file in the singular', () => {
    expect(progressText({ current: 1, total: 1, sentBytes: 1_320_000, totalBytes: 4_800_000 })).toBe(
      'Uploading 1 of 1 file · 1.3 of 4.8 MB',
    )
  })
})
