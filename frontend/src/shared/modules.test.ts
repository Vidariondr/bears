import { describe, expect, it } from 'vitest'
import { audioEditorLink, type EnabledModules } from './modules'

const ALL_ON: EnabledModules = {
  discovery: true,
  downloader: true,
  importer: true,
  library: true,
  audio_editor: true,
}

describe('the link that sends a Library track to the audio editor', () => {
  it('opens the audio editor on that track', () => {
    expect(audioEditorLink(42, ALL_ON)).toBe('/audio-editor?track=42')
  })

  it('is absent when the audio editor module is disabled', () => {
    expect(audioEditorLink(42, { ...ALL_ON, audio_editor: false })).toBeNull()
  })

  it('is absent until Bears has said which modules are enabled', () => {
    expect(audioEditorLink(42, null)).toBeNull()
  })
})
