import { describe, expect, it } from 'vitest'
import { fileFacts } from './fileFacts'

describe("the band's file line", () => {
  it('reads artist · format · length', () => {
    const track = { source_path: '/import/Dua Lipa - Levitating.flac', existing_tags: { artist: 'Dua Lipa' }, length: 203.4 }
    expect(fileFacts(track)).toBe('Dua Lipa · FLAC · 3:23')
  })

  it('says when the file has no artist tag, and leaves out an unknown length', () => {
    expect(fileFacts({ source_path: 'C:\\import\\track.m4a', existing_tags: {}, length: null })).toBe('no artist tag · M4A')
  })
})
