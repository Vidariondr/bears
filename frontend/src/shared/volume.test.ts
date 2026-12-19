import { describe, expect, it } from 'vitest'
import { initialVolume } from './volume'

describe('the volume the player starts at', () => {
  it('is the app-wide remembered volume', () => {
    expect(initialVolume({ 'bears.volume': '0.4', 'bears.importer.volume': '0.8' })).toBe(0.4)
  })

  it("falls back to the importer's old setting, so users keep it", () => {
    expect(initialVolume({ 'bears.importer.volume': '0.8' })).toBe(0.8)
  })

  it('is full volume when nothing usable is stored', () => {
    expect(initialVolume({})).toBe(1)
    expect(initialVolume({ 'bears.volume': 'loud' })).toBe(1)
    expect(initialVolume({ 'bears.volume': '1.5' })).toBe(1)
  })
})
