import { describe, expect, it } from 'vitest'
import { qualityRangeProblem } from './qualityRange'

const SCALE = [
  { id: 'flac-24', label: 'FLAC 24-bit' },
  { id: 'flac-16', label: 'FLAC 16-bit' },
  { id: 'mp3-320', label: 'MP3 320' },
  { id: 'mp3-v0', label: 'MP3 V0' },
]

describe('qualityRangeProblem', () => {
  it('accepts a floor below the ceiling', () => {
    expect(qualityRangeProblem(SCALE, 'mp3-v0', 'flac-16')).toBeNull()
  })

  it('accepts a floor equal to the ceiling', () => {
    expect(qualityRangeProblem(SCALE, 'mp3-320', 'mp3-320')).toBeNull()
  })

  it('refuses a floor better than the ceiling', () => {
    expect(qualityRangeProblem(SCALE, 'flac-24', 'mp3-320')).toBe(
      "The lowest quality can't be better than the highest quality.",
    )
  })

  it('refuses a point off the scale', () => {
    expect(qualityRangeProblem(SCALE, 'mp3-64', 'flac-16')).toBe(
      "That quality isn't one of the choices.",
    )
  })
})
