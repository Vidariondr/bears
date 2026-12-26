import { describe, expect, it } from 'vitest'
import {
  EMPTY_DRAFT,
  draftFromEdits,
  editCount,
  editsFromDraft,
  handDraft,
  handFromDraft,
  namesOf,
  namesText,
  shownAlbum,
  shownTrack,
  withAlbumField,
  withTrackField,
} from './albumTagEdits'

const TRACK = { disc: 1, position: 2, title: 'Get Lucky', artist: 'Daft Punk feat. Pharrell', artists: ['Daft Punk', 'Pharrell'] }
const ALBUM = { album: 'Random Access Memories', album_artist: 'Daft Punk', album_artists: ['Daft Punk'] }

describe('Separate artists text ↔ list', () => {
  it('splits on ";", trims, and drops blank names', () => {
    expect(namesOf(' K/DA ;; Madison Beer; ')).toEqual(['K/DA', 'Madison Beer'])
  })

  it('reads an empty field as no list (Navidrome splits the credit)', () => {
    expect(namesOf('  ')).toEqual([])
  })

  it('writes a list back with "; " between the names', () => {
    expect(namesText(['Daft Punk', 'Pharrell'])).toBe('Daft Punk; Pharrell')
    expect(namesOf(namesText(['AC/DC', 'Bon Scott']))).toEqual(['AC/DC', 'Bon Scott'])
  })
})

describe('Edit tags on a Release track', () => {
  it("shows the Release's tags until the user edits them", () => {
    expect(shownTrack(TRACK, EMPTY_DRAFT)).toEqual({
      title: 'Get Lucky',
      artist: 'Daft Punk feat. Pharrell',
      artistsText: 'Daft Punk; Pharrell',
      artists: ['Daft Punk', 'Pharrell'],
    })
  })

  it("drops the Release's Separate artists once the Artist is edited", () => {
    const draft = withTrackField(EMPTY_DRAFT, TRACK, 'artist', 'Daft Punk & Pharrell')
    expect(shownTrack(TRACK, draft)).toMatchObject({ artist: 'Daft Punk & Pharrell', artistsText: '', artists: [] })
    expect(editsFromDraft(draft).tracks['1-2']).toEqual({ artist: 'Daft Punk & Pharrell' })
  })

  it('keeps Separate artists the user fills for an edited Artist', () => {
    let draft = withTrackField(EMPTY_DRAFT, TRACK, 'artist', 'Daft Punk & Pharrell')
    draft = withTrackField(draft, TRACK, 'artists', 'Daft Punk; Pharrell Williams')
    expect(editsFromDraft(draft).tracks['1-2']).toEqual({
      artist: 'Daft Punk & Pharrell',
      artists: ['Daft Punk', 'Pharrell Williams'],
    })
  })

  it('forgets a field typed back to what the Release says', () => {
    const draft = withTrackField(withTrackField(EMPTY_DRAFT, TRACK, 'title', 'Get Lucky (Radio Edit)'), TRACK, 'title', 'Get Lucky')
    expect(editCount(draft)).toBe(0)
    expect(editsFromDraft(draft).tracks).toEqual({})
  })
})

describe('Tag by hand', () => {
  const hand = {
    album: { album: 'Live in Boston', album_artist: 'Pixies', year: null, genre: [] },
    rows: [{ member_id: 'p1', disc: null, track: 1, title: 'Debaser', artist: 'Pixies & Kim Deal', artists: ['Pixies', 'Kim Deal'] }],
  }

  it('round-trips through the form', () => {
    const draft = handDraft(hand)
    expect(draft.rows[0]).toEqual({ member_id: 'p1', disc: '', track: '1', title: 'Debaser', artist: 'Pixies & Kim Deal', artists: 'Pixies; Kim Deal' })
    expect(handFromDraft(draft)).toEqual(hand)
  })

  it('sends a typed track number as a number, and a blank one as none', () => {
    const draft = handDraft(hand)
    draft.rows[0] = { ...draft.rows[0], track: ' 7 ', disc: '' }
    expect(handFromDraft(draft).rows[0]).toMatchObject({ track: 7, disc: null })
    draft.rows[0] = { ...draft.rows[0], track: 'x' }
    expect(handFromDraft(draft).rows[0].track).toBeNull()
  })
})

describe('Edit tags on the album', () => {
  it('counts every edited field, and drops the Separate album artists with an edited album artist', () => {
    let draft = withAlbumField(EMPTY_DRAFT, ALBUM, 'album_artist', 'Thomas & Guy-Manuel')
    draft = withAlbumField(draft, ALBUM, 'year', '2013')
    draft = withTrackField(draft, TRACK, 'title', 'Lucky')
    expect(editCount(draft)).toBe(3)
    expect(shownAlbum(ALBUM, draft)).toMatchObject({ album_artist: 'Thomas & Guy-Manuel', album_artists: [] })
    expect(editsFromDraft(draft).album).toEqual({ album_artist: 'Thomas & Guy-Manuel', year: 2013 })
  })

  it('reads stored edits back into the form', () => {
    const edits = { album: { genre: ['House', 'Disco'], year: 2013 }, tracks: { '1-2': { title: 'Lucky', artist: null, artists: null } } }
    const draft = draftFromEdits(edits)
    expect(draft).toEqual({ album: { genre: 'House; Disco', year: '2013' }, tracks: { '1-2': { title: 'Lucky' } } })
    expect(editsFromDraft(draft)).toEqual({ album: { genre: ['House', 'Disco'], year: 2013 }, tracks: { '1-2': { title: 'Lucky' } } })
  })
})
