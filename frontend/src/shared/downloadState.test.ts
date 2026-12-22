import { describe, expect, it } from 'vitest'
import { downloadStateLabel } from './downloadState'

describe('what a row says about its Download request', () => {
  it('names the request while it is on its way', () => {
    expect(downloadStateLabel('requested', 'Requested')).toBe('Requested')
    expect(downloadStateLabel('requested', 'Redownload requested')).toBe('Redownload requested')
  })

  it('says the same once it arrived or failed, whatever the row', () => {
    expect(downloadStateLabel('arrived', 'Requested')).toBe('Waiting in import')
    expect(downloadStateLabel('failed', 'Requested')).toBe('Download failed')
    expect(downloadStateLabel('waiting', 'Redownload requested')).toBe('Waiting for a pick')
  })
})
