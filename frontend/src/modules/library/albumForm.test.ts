import { describe, expect, it } from 'vitest'
import type { AlbumFields } from './api'
import { albumFormChanges, albumFormFromFields, invalidAlbumFields } from './albumForm'

const FIELDS: AlbumFields = {
  album: { value: 'Doolittle', mixed: false },
  album_artist: { value: 'Pixies', mixed: false },
  album_artists: { value: null, mixed: false },
  year: { value: null, mixed: true },
}

describe('albumFormChanges', () => {
  it('sends nothing for an untouched form, mixed fields included', () => {
    expect(albumFormChanges(FIELDS, albumFormFromFields(FIELDS))).toEqual({})
  })

  it('sends a renamed album and a typed-in mixed year', () => {
    const form = { ...albumFormFromFields(FIELDS), album: 'Doolittle (Remaster)', year: '2014' }
    expect(albumFormChanges(FIELDS, form)).toEqual({ album: 'Doolittle (Remaster)', year: 2014 })
  })

  it('clears a common field emptied, but leaves an empty mixed field alone', () => {
    const form = { ...albumFormFromFields(FIELDS), album_artist: '  ', year: '' }
    expect(albumFormChanges(FIELDS, form)).toEqual({ album_artist: null })
  })

  it('splits Separate album artists on semicolons', () => {
    const form = { ...albumFormFromFields(FIELDS), album_artists: 'Pixies; Kim Deal' }
    expect(albumFormChanges(FIELDS, form)).toEqual({ album_artists: ['Pixies', 'Kim Deal'] })
  })
})

describe('invalidAlbumFields', () => {
  it('flags a year that is not a whole number', () => {
    expect(invalidAlbumFields({ ...albumFormFromFields(FIELDS), year: '19x9' })).toEqual(['year'])
  })
})
