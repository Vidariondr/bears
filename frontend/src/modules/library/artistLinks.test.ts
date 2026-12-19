import { describe, expect, it } from 'vitest'
import { artistLinks } from './artistLinks'

describe('an artist value with each artist clickable', () => {
  it('keeps the join words as plain text between the names', () => {
    expect(artistLinks('Daft Punk feat. Pharrell Williams', ['Daft Punk', 'Pharrell Williams'])).toEqual([
      { name: 'Daft Punk' },
      { text: ' feat. ' },
      { name: 'Pharrell Williams' },
    ])
  })

  it('is one name when the value is one artist', () => {
    expect(artistLinks('Air', ['Air'])).toEqual([{ name: 'Air' }])
  })

  it('shows the value, then the names, when they are not all in it in order', () => {
    expect(artistLinks('Somebody & Pharrell', ['Somebody', 'Pharrell Williams'])).toEqual([
      { text: 'Somebody & Pharrell' },
      { text: ' (' },
      { name: 'Somebody' },
      { text: ', ' },
      { name: 'Pharrell Williams' },
      { text: ')' },
    ])
  })

  it('is nothing for no value', () => {
    expect(artistLinks(null, [])).toEqual([])
  })
})
