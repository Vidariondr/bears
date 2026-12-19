import { describe, expect, it } from 'vitest'
import type { Proposal } from './api'
import { checkedForLink, linkAllProgress, proposalDetails } from './linkAll'

const confident: Proposal = {
  kind: 'confident',
  source: 'musicbrainz',
  release_id: 'abc',
  url: 'https://musicbrainz.org/release/abc',
  title: 'Doolittle',
  date: '1989-04-17',
  editions: 1,
  missing_count: 0,
}

describe('proposalDetails', () => {
  it('names the source and leaves out a single edition and no Missing tracks', () => {
    expect(proposalDetails(confident)).toEqual(['1989-04-17 · MusicBrainz'])
  })

  it('says how many identical editions it stands for and the Missing tracks it adds', () => {
    expect(proposalDetails({ ...confident, editions: 3, missing_count: 2, date: null })).toEqual([
      'MusicBrainz',
      '1 of 3 identical editions',
      '+2 Missing tracks',
    ])
    expect(proposalDetails({ ...confident, missing_count: 1 })).toContain('+1 Missing track')
  })
})

describe('linkAllProgress', () => {
  it('counts albums done out of the total', () => {
    expect(linkAllProgress({ done: 1200, total: 2000, text: '' })).toBe('Linking albums: 1,200 / 2,000')
  })

  it('says it is starting before the first report', () => {
    expect(linkAllProgress(null)).toBe('Linking albums…')
  })
})

describe('checkedForLink', () => {
  const albums = [
    { id: 1, proposal: confident },
    { id: 2, proposal: { ...confident, kind: 'ambiguous' as const, source: null, release_id: null } },
    { id: 3, proposal: confident },
    { id: 4, proposal: null },
  ]

  it('takes every confident proposal the user did not uncheck', () => {
    expect(checkedForLink(albums, new Set([3]))).toEqual([1])
    expect(checkedForLink(albums, new Set())).toEqual([1, 3])
  })
})
