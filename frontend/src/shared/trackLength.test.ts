import { describe, expect, it } from 'vitest'
import { trackLength } from './trackLength'

describe('a track length', () => {
  it('is minutes and seconds', () => {
    expect(trackLength(187.4)).toBe('3:07')
  })

  it('has hours for long tracks', () => {
    expect(trackLength(3725)).toBe('1:02:05')
  })

  it('is blank when unknown', () => {
    expect(trackLength(null)).toBe('')
  })
})
