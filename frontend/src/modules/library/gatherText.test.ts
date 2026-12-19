import { describe, expect, it } from 'vitest'
import { gatherHeadline } from './gatherText'

describe('gatherHeadline', () => {
  it('counts tracks and folders', () => {
    expect(gatherHeadline(12, 2, 'Pixies/Doolittle')).toBe(
      'Move 12 tracks from 2 folders into Pixies/Doolittle',
    )
  })

  it('says one track in the singular', () => {
    expect(gatherHeadline(1, 2, 'Pixies/Doolittle')).toBe(
      'Move 1 track from 2 folders into Pixies/Doolittle',
    )
  })
})
