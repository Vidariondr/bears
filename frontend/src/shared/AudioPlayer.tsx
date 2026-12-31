import { useEffect, useRef, useState } from 'react'
import { BUTTON_SECONDARY } from './controls'
import { loadVolume, saveVolume } from './volume'

function formatTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return `${m}:${s.toString().padStart(2, '0')}`
}

type Props = {
  /** The streaming URL (Range-capable, so seeking works). */
  src: string
  /** False for a format browsers can't decode (see `isPreviewable`). */
  previewable: boolean
  /** Start playing on mount (the Library's play buttons). */
  autoPlay?: boolean
}

/**
 * The app's one audio player: play/pause, seek and volume for one track. Callers key it by
 * track, so a different track remounts it, and the unmount cleanup pauses the old element (a
 * detached <audio> would otherwise keep playing). Volume is remembered app-wide.
 */
export function AudioPlayer({ src, previewable, autoPlay = false }: Props) {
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
    // StrictMode (dev) runs the cleanup below once and mounts again on the same element, which
    // React doesn't give its unchanged `src` back.
    if (audio && !audio.getAttribute('src')) audio.setAttribute('src', src)
    if (autoPlay && audio) play(audio)
    return () => {
      if (!audio) return
      audio.pause()
      // Stop its loading too: a detached element keeps fetching, and a file moved meanwhile (an
      // Incoming track just accepted or rejected) answers 404 in the console (#38).
      audio.removeAttribute('src')
      audio.load()
    }
    // Only on mount: a new track is a new mount.
  }, [])

  if (!previewable || failed) {
    return <p className="text-sm text-muted">Preview not available for this format.</p>
  }

  function play(audio: HTMLAudioElement) {
    audio.play().catch((err: unknown) => {
      // AbortError just means a pause interrupted play(); only a decode failure is fatal.
      if (err instanceof DOMException && err.name === 'NotSupportedError') setFailed(true)
    })
  }

  const toggle = () => {
    const audio = audioRef.current
    if (!audio) return
    if (audio.paused) play(audio)
    else audio.pause()
  }

  return (
    <div className="flex min-w-0 items-center gap-2">
      <audio
        ref={audioRef}
        src={src}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onDurationChange={(e) => setDuration(e.currentTarget.duration)}
        onError={() => setFailed(true)}
      />
      <button type="button" className={`${BUTTON_SECONDARY} w-14 shrink-0`} onClick={toggle}>
        {playing ? 'Pause' : 'Play'}
      </button>
      <span className="w-10 shrink-0 text-right text-xs tabular-nums text-muted">{formatTime(currentTime)}</span>
      <input
        type="range"
        aria-label="Seek"
        className="w-[20rem] min-w-0 shrink accent-accent"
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
      <span className="w-10 shrink-0 text-xs tabular-nums text-muted">{formatTime(duration)}</span>
      <input
        type="range"
        aria-label="Volume"
        title="Volume"
        className="w-20 min-w-0 shrink accent-accent"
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
