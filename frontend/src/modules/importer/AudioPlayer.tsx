import { useEffect, useRef, useState } from 'react'
import { pendingAudioUrl, type PendingImport } from './api'
import { BUTTON_SECONDARY } from './tagFields'

/** Browsers can't decode AIFF, so don't render a player that would just sit there silent. */
const UNPLAYABLE_EXTENSIONS = ['.aif', '.aiff', '.aifc']

const VOLUME_KEY = 'bears.importer.volume'

function loadVolume(): number {
  try {
    const v = Number(localStorage.getItem(VOLUME_KEY))
    return localStorage.getItem(VOLUME_KEY) !== null && v >= 0 && v <= 1 ? v : 1
  } catch {
    return 1
  }
}

function saveVolume(v: number) {
  try {
    localStorage.setItem(VOLUME_KEY, String(v))
  } catch {
    // Private mode or blocked storage: volume just won't be remembered.
  }
}

function isPreviewable(sourcePath: string): boolean {
  const lower = sourcePath.toLowerCase()
  return !UNPLAYABLE_EXTENSIONS.some((ext) => lower.endsWith(ext))
}

function formatTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

type Props = { track: PendingImport }

/**
 * Play/pause, seek and volume for an Incoming track. DetailPanel is keyed by track id, so switching
 * Incoming track remounts this, and the unmount cleanup pauses the old element (a detached <audio>
 * would otherwise keep playing). Volume is remembered across tracks.
 */
export function AudioPlayer({ track }: Props) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [failed, setFailed] = useState(false)
  const [volume, setVolume] = useState(loadVolume)

  useEffect(() => {
    if (audioRef.current) audioRef.current.volume = volume
  }, [volume])

  useEffect(() => {
    const audio = audioRef.current
    return () => {
      audio?.pause()
    }
  }, [])

  if (!isPreviewable(track.source_path) || failed) {
    return <p className="text-sm text-bear-brown-300">Preview not available for this format.</p>
  }

  const toggle = () => {
    const audio = audioRef.current
    if (!audio) return
    if (audio.paused) {
      audio.play().catch((err: unknown) => {
        // AbortError just means a pause interrupted play(); only a decode failure is fatal.
        if (err instanceof DOMException && err.name === 'NotSupportedError') setFailed(true)
      })
    } else {
      audio.pause()
    }
  }

  return (
    <div className="flex items-center gap-2">
      <audio
        ref={audioRef}
        src={pendingAudioUrl(track.id)}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onDurationChange={(e) => setDuration(e.currentTarget.duration)}
        onError={() => setFailed(true)}
      />
      <button type="button" className={`${BUTTON_SECONDARY} w-14`} onClick={toggle}>
        {playing ? 'Pause' : 'Play'}
      </button>
      <span className="w-10 text-right text-xs tabular-nums text-bear-brown-300">{formatTime(currentTime)}</span>
      <input
        type="range"
        aria-label="Seek"
        className="min-w-0 flex-1 accent-bear-yellow-500"
        min={0}
        max={Number.isFinite(duration) && duration > 0 ? duration : 0}
        step={0.1}
        value={currentTime}
        disabled={!(duration > 0)}
        onChange={(e) => {
          const audio = audioRef.current
          if (!audio) return
          const t = Number(e.target.value)
          audio.currentTime = t
          setCurrentTime(t)
        }}
      />
      <span className="w-10 text-xs tabular-nums text-bear-brown-300">{formatTime(duration)}</span>
      <input
        type="range"
        aria-label="Volume"
        title="Volume"
        className="w-20 accent-bear-yellow-500"
        min={0}
        max={1}
        step={0.05}
        value={volume}
        onChange={(e) => {
          const v = Number(e.target.value)
          setVolume(v)
          saveVolume(v)
        }}
      />
    </div>
  )
}
