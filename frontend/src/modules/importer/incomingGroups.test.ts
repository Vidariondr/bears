import { describe, expect, it } from 'vitest'
import type { IncomingAlbum, PendingImport } from './api'
import { groupIncoming } from './incomingGroups'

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
