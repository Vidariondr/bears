import { describe, expect, it } from 'vitest'
import type { Replacement } from './api'
import { audioChange, replacementText } from './replacement'

const debaser: Replacement = {
  track_id: 7,
  album: 'Doolittle',
  disc: 1,
  track: 1,
  old: { format: 'mp3', bitrate: 128000, length: 172.4 },
  new: { format: 'flac', bitrate: 912345, length: 173.1 },
  length_differs: false,
  waiting: null,
}

describe('what a Replacement Candidate says', () => {
  it('names the Library track it replaces', () => {
    expect(replacementText(debaser)).toBe('Replaces Doolittle track 1 (your Library)')
  })

  it('copes with a track without album or number', () => {
    expect(replacementText({ ...debaser, album: null, track: null })).toBe('Replaces the track (your Library)')
  })

  it('compares the old audio with the new', () => {
    expect(audioChange(debaser)).toBe('MP3 128 kbps 2:52 → FLAC 912 kbps 2:53')
  })

  it('leaves out what is not known', () => {
    expect(audioChange({ ...debaser, new: { format: 'opus', bitrate: null, length: null } })).toBe(
      'MP3 128 kbps 2:52 → OPUS',
    )
  })
})
