import { describe, expect, it } from 'vitest'
import type { EnabledModules } from '../../shared/modules'
import { importerOffNote } from './importerOff'

const ALL_ON: EnabledModules = {
  discovery: true,
  downloader: true,
  importer: true,
  library: true,
  audio_editor: true,
}

describe('the Downloader page’s note about the importer', () => {
  it('says downloads stay in the import folder while the importer is turned off', () => {
    expect(importerOffNote({ ...ALL_ON, importer: false })).toBe(
      'The importer is turned off, so finished downloads stay in the import folder until it’s turned back on.',
    )
  })

  it('is absent while the importer is on, or until Bears has said', () => {
    expect(importerOffNote(ALL_ON)).toBeNull()
    expect(importerOffNote(null)).toBeNull()
  })
})
