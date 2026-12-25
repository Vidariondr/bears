import { describe, expect, it } from 'vitest'
import { discographyGroups } from './discography'

const release = (title: string, record_type: string | null) => ({ title, record_type })

describe('discographyGroups', () => {
  it('groups releases into Albums, EPs and Singles, keeping their order', () => {
    const groups = discographyGroups([
      release('Single 2', 'single'),
      release('Album 2', 'album'),
      release('EP', 'ep'),
      release('Album 1', 'album'),
      release('Single 1', 'single'),
    ])

    expect(groups.map((g) => [g.title, g.releases.map((r) => r.title)])).toEqual([
      ['Albums', ['Album 2', 'Album 1']],
      ['EPs', ['EP']],
      ['Singles', ['Single 2', 'Single 1']],
    ])
  })

  it('leaves out a group with no releases, and any other kind of release', () => {
    const groups = discographyGroups([release('Single', 'single'), release('Best Of', 'compile'), release('?', null)])

    expect(groups.map((g) => [g.title, g.releases.map((r) => r.title)])).toEqual([['Singles', ['Single']]])
  })
})
