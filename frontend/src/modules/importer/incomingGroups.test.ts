import { describe, expect, it } from 'vitest'
import type { IncomingAlbum, PendingImport } from './api'
import { albumHeading, groupIncoming, pickedSingles } from './incomingGroups'

function track(id: string): PendingImport {
  return { id } as PendingImport
}

function album(id: string, folder: string | null, member_ids: string[]): IncomingAlbum {
  return { id, folder, member_ids }
}

describe('groupIncoming', () => {
  it('puts each Incoming album’s members in its box, in the album’s order, and the rest under Single tracks', () => {
    const tracks = [track('loose'), track('d2'), track('d1')]

    const groups = groupIncoming(tracks, [album('a', 'Pixies/Doolittle', ['d1', 'd2'])])

    expect(groups.albums.map((a) => [a.id, a.folder, a.members.map((m) => m.id)])).toEqual([
      ['a', 'Pixies/Doolittle', ['d1', 'd2']],
    ])
    expect(groups.singles.map((t) => t.id)).toEqual(['loose'])
  })

  it('shows an Incoming album with only one member left in the list under Single tracks', () => {
    // d2 was just accepted and dropped from the list before the albums refresh landed.
    const groups = groupIncoming([track('d1'), track('loose')], [album('a', 'Doolittle', ['d1', 'd2'])])

    expect(groups.albums).toEqual([])
    expect(groups.singles.map((t) => t.id)).toEqual(['d1', 'loose'])
  })

  it('keeps a box the backend shows with one member: an Accept album still adding, or waiting for Try again', () => {
    const groups = groupIncoming([track('d2'), track('loose')], [album('a', 'Doolittle', ['d2'])])

    expect(groups.albums.map((a) => a.members.map((m) => m.id))).toEqual([['d2']])
    expect(groups.singles.map((t) => t.id)).toEqual(['loose'])
  })

  it('lists the tracks in the order the page shows them: album members first, then single tracks', () => {
    const groups = groupIncoming(
      [track('loose'), track('d1'), track('d2')],
      [album('a', 'Doolittle', ['d1', 'd2'])],
    )

    expect(groups.shown.map((t) => t.id)).toEqual(['d1', 'd2', 'loose'])
  })
})

describe('pickedSingles', () => {
  it('keeps the ticked single tracks in list order, dropping ones that left or are requested', () => {
    const singles = [track('c'), { ...track('r'), requested: true }, track('a'), track('b')]

    expect(pickedSingles(['b', 'gone', 'r', 'c'], singles)).toEqual(['c', 'b'])
  })
})

describe('albumHeading', () => {
  it('names a folder’s album by its folder, one grouped by hand by its first member’s album tag', () => {
    expect(albumHeading({ id: 'a', folder: 'Pixies/Doolittle', members: [] })).toEqual({
      name: 'Doolittle',
      where: 'Pixies/Doolittle/',
    })
    const tagged = { ...track('x'), existing_tags: { album: 'Mixtape' } }
    expect(albumHeading({ id: 'a', folder: null, members: [tagged] })).toEqual({
      name: 'Mixtape',
      where: 'grouped by hand',
    })
    const untagged = { ...track('x'), existing_tags: {} }
    expect(albumHeading({ id: 'a', folder: null, members: [untagged] }).name).toBe('Incoming album')
  })
})
