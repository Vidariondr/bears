import { describe, expect, it } from 'vitest'
import { ALL_ON, type EnabledModules } from '../shared/modules'
import { enabledModules, homePath, moduleLabel } from './modules'

const ALL_OFF: EnabledModules = {
  discovery: false,
  downloader: false,
  importer: false,
  library: false,
  audio_editor: false,
}

describe('the nav entries', () => {
  it('are every module when all are enabled', () => {
    expect(enabledModules(ALL_ON).map((m) => m.label)).toEqual([
      'Discovery',
      'Downloader',
      'Importer',
      'Library',
      'Audio Editor',
    ])
  })

  it('leave out a disabled module', () => {
    expect(enabledModules({ ...ALL_ON, downloader: false, audio_editor: false }).map((m) => m.path)).toEqual([
      '/discovery',
      '/importer',
      '/library',
    ])
  })

  it('are none with every module disabled, or until Bears has said which are enabled', () => {
    expect(enabledModules(ALL_OFF)).toEqual([])
    expect(enabledModules(null)).toEqual([])
  })
})

describe('the home page', () => {
  it('is Discovery when it is enabled', () => {
    expect(homePath(ALL_ON)).toBe('/discovery')
  })

  it('is the first enabled module otherwise', () => {
    expect(homePath({ ...ALL_ON, discovery: false, downloader: false })).toBe('/importer')
  })

  it('is Settings with every module disabled', () => {
    expect(homePath(ALL_OFF)).toBe('/settings')
  })
})

describe('a module’s label', () => {
  it('is the name the nav shows', () => {
    expect(moduleLabel('audio_editor')).toBe('Audio Editor')
    expect(moduleLabel('importer')).toBe('Importer')
  })
})
