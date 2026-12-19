import { describe, expect, it } from 'vitest'
import { downloadLabel, findAllMissing } from './downloadText'

describe('downloadLabel', () => {
  it('names a Redownload on a track row and a download on a Missing track row', () => {
    expect(downloadLabel('requested', 'track')).toBe('Redownload requested')
    expect(downloadLabel('requested', 'missing')).toBe('Download requested')
  })

  it('reads the same for both once the file arrived or the download failed', () => {
    expect(downloadLabel('arrived', 'track')).toBe('Waiting in import')
    expect(downloadLabel('arrived', 'missing')).toBe('Waiting in import')
    expect(downloadLabel('failed', 'missing')).toBe('Download failed')
  })
})

describe('findAllMissing', () => {
  const missing = (id: string, status: 'requested' | 'arrived' | 'failed' | null) => ({
    release_track_id: id,
    download: status && { id: 1, status, error: null },
  })

  it('counts the Missing tracks not already on their way, failed ones included', () => {
    const rows = [missing('a', null), missing('b', 'requested'), missing('c', 'arrived'), missing('d', 'failed')]
    expect(findAllMissing(rows)).toBe(2)
  })

  it('skips a release track without an id: it cannot be requested', () => {
    expect(findAllMissing([{ release_track_id: null, download: null }])).toBe(0)
  })
})
