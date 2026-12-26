import { describe, expect, it } from 'vitest'
import { renameOnto, spellingsLine, spellingText } from './spellingsText'

describe('spellingsLine', () => {
  it('counts the artists', () => {
    expect(spellingsLine(1)).toBe('1 artist is spelled two ways')
    expect(spellingsLine(3)).toBe('3 artists are spelled two ways')
  })
})

describe('spellingText', () => {
  it('names the spelling with its track count', () => {
    expect(spellingText({ name: 'All-4-One', tracks: 12 })).toBe('All-4-One · 12 tracks')
    expect(spellingText({ name: 'All‐4‐One', tracks: 1 })).toBe('All‐4‐One · 1 track')
  })
})

describe('renameOnto', () => {
  it('renames every other spelling onto the kept one', () => {
    expect(renameOnto(['AronChupa', 'ARONCHUPA', 'Aronchupa'], 'AronChupa')).toEqual({
      name: 'ARONCHUPA',
      also: ['Aronchupa'],
      newName: 'AronChupa',
    })
    expect(renameOnto(['All-4-One', 'All‐4‐One'], 'All‐4‐One')).toEqual({
      name: 'All-4-One',
      also: [],
      newName: 'All‐4‐One',
    })
  })
})
