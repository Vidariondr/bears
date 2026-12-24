import { describe, expect, it } from 'vitest'
import { trackMeta } from './trackMeta'

describe('the header line under the title', () => {
  it('is the format and the bitrate in kbps', () => {
    expect(trackMeta({ format: 'flac', bitrate: 911_532 })).toBe('FLAC · 912 kbps')
  })

  it('is just the format when the bitrate is unknown', () => {
    expect(trackMeta({ format: 'mp3', bitrate: null })).toBe('MP3')
  })
})
