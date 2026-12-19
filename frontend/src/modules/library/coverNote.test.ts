import { describe, expect, it } from 'vitest'
import { coverChangeNote } from './coverNote'

describe('coverChangeNote', () => {
  it('embedded mode embeds the cover in every track', () => {
    expect(coverChangeNote('embedded', false, false)).toBe('The cover you pick is embedded in every track of this album.')
  })

  it('embedded mode warns that a Folder cover still shows in Navidrome', () => {
    expect(coverChangeNote('embedded', true, false)).toBe(
      'The cover you pick is embedded in every track of this album. Navidrome will still show the cover file in the album folder.',
    )
  })

  it('file mode replaces the folder cover and clears embedded ones', () => {
    expect(coverChangeNote('file', true, false)).toBe(
      'The cover you pick replaces the cover file in the album folder; covers embedded in the tracks are removed.',
    )
  })

  it('file mode on a Scattered album covers every folder', () => {
    expect(coverChangeNote('file', false, true)).toBe(
      'The cover you pick becomes the cover file in each of the album’s folders; covers embedded in the tracks are removed.',
    )
  })
})
