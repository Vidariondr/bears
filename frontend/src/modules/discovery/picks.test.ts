import { describe, expect, it } from 'vitest'
import { downloadButtonLabel, pickable, requestLabel } from './picks'

const track = { library_track_id: null, request: null }

describe('which Playlist tracks can be picked to download', () => {
  it('is a track neither In Library nor already on its way', () => {
    expect(pickable(track)).toBe(true)
    expect(pickable({ ...track, library_track_id: 7 })).toBe(false)
    expect(pickable({ ...track, request: { id: 1, status: 'requested', error: null } })).toBe(false)
    expect(pickable({ ...track, request: { id: 1, status: 'arrived', error: null } })).toBe(false)
  })

  it('takes a failed one again', () => {
    expect(pickable({ ...track, request: { id: 1, status: 'failed', error: 'nothing found' } })).toBe(true)
  })
})

describe('what a row says about its request', () => {
  it('says requested, in the importer, or failed', () => {
    expect(requestLabel('requested')).toBe('Requested')
    expect(requestLabel('arrived')).toBe('In the importer')
    expect(requestLabel('failed')).toBe('Download failed')
  })
})

describe('the Download button', () => {
  it('counts the picked tracks', () => {
    expect(downloadButtonLabel(1)).toBe('Download 1 track')
    expect(downloadButtonLabel(3)).toBe('Download 3 tracks')
  })
})
