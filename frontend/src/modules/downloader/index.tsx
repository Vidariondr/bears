import { ModulePage } from '../../shared/ModulePage'

export default function DownloaderPage() {
  return (
    <ModulePage
      title="Downloader"
      apiPath="downloader"
      description="Fetches audio via slskd (Soulseek) or bundled yt-dlp and drops it into the import folder."
    />
  )
}
