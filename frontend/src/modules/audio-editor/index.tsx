import { ModulePage } from '../../shared/ModulePage'

export default function AudioEditorPage() {
  return (
    <ModulePage
      title="Audio Editor"
      apiPath="audio-editor"
      description="Trim excess audio out of a track with ffmpeg."
    />
  )
}
