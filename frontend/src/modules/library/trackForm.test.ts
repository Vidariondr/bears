import { describe, expect, it } from 'vitest'
import type { TrackTags } from './api'
import { formChanges, formFromTags, invalidFields } from './trackForm'

const TAGS: TrackTags = {
  title: 'Debaser',
  artist: 'Pixies feat. Kim Deal',
  artists: ['Pixies', 'Kim Deal'],
  album: 'Doolittle',
  album_artist: 'Pixies',
  album_artists: null,
  track: 1,
  disc: null,
  year: 1989,
  genre: ['Rock', 'Indie'],
  musicbrainz_trackid: null,
  musicbrainz_releasetrackid: 'rt-1',
  musicbrainz_albumid: null,
  isrc: 'USX',
}

describe('formFromTags', () => {
  it('types Separate artists with "; " and numbers as text', () => {
    const form = formFromTags(TAGS)
    expect(form.artists).toBe('Pixies; Kim Deal')
    expect(form.album_artists).toBe('')
    expect(form.track).toBe('1')
    expect(form.disc).toBe('')
  })

  it('types the genres like Separate artists', () => {
    expect(formFromTags(TAGS).genre).toBe('Rock; Indie')
    expect(formChanges(TAGS, { ...formFromTags(TAGS), genre: 'Rock' })).toEqual({ genre: ['Rock'] })
  })
})

describe('formChanges', () => {
  it('is empty when nothing changed', () => {
    expect(formChanges(TAGS, formFromTags(TAGS))).toEqual({})
  })

  it('sends only the changed fields, typed', () => {
    const form = { ...formFromTags(TAGS), title: 'Debaser (Live)', year: '1990', album_artists: 'Pixies;  Frank Black ' }
    expect(formChanges(TAGS, form)).toEqual({
      title: 'Debaser (Live)',
      year: 1990,
      album_artists: ['Pixies', 'Frank Black'],
    })
  })

  it('sends a cleared field as null, so it is removed', () => {
    const form = { ...formFromTags(TAGS), year: '', artists: '  ' }
    expect(formChanges(TAGS, form)).toEqual({ year: null, artists: null })
  })

  it('ignores whitespace-only differences', () => {
    const form = { ...formFromTags(TAGS), title: ' Debaser ', artists: 'Pixies ;Kim Deal' }
    expect(formChanges(TAGS, form)).toEqual({})
  })
})

describe('invalidFields', () => {
  it('names number fields that are not whole numbers', () => {
    const form = { ...formFromTags(TAGS), track: 'one', year: '1989', disc: '2.5' }
    expect(invalidFields(form)).toEqual(['track', 'disc'])
  })
})
