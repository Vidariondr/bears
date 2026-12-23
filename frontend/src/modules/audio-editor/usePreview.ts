import { useCallback, useEffect, useRef, useState } from 'react'

/** The preview stream of a track (`GET /api/audio-editor/tracks/{id}/audio`): Range-capable, and
 * FLAC in place of AIFF. */
export function previewUrl(trackId: number): string {
  return `/api/audio-editor/tracks/${trackId}/audio`
}

type Graph = { context: AudioContext; gain: GainNode }

/** The editor's player: the page's one `<audio>` element (render it with `audioRef`), routed
 * through a Web Audio gain node. The gain is unity for now; the cut's fades drive it later
 * through `gainNode()` (null until the first Play, since an AudioContext needs a user gesture).
 * `time` is the playhead in track seconds, updated every frame while playing. */
export function usePreview() {
  const audioRef = useRef<HTMLAudioElement>(null)
  const graph = useRef<Graph | null>(null)
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)

  // The graph can be built once per element only (createMediaElementSource), so it's made on the
  // first Play and kept; closed when the page goes.
  useEffect(
    () => () => {
      void graph.current?.context.close()
      graph.current = null
    },
    [],
  )

  const connect = useCallback((audio: HTMLAudioElement): Graph => {
    if (graph.current) return graph.current
    const context = new AudioContext()
    const gain = context.createGain()
    gain.gain.value = 1
    context.createMediaElementSource(audio).connect(gain).connect(context.destination)
    graph.current = { context, gain }
    return graph.current
  }, [])

  // The playhead follows the element: every frame while playing, and on any seek or stop.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return
    let frame = 0
    const tick = () => {
      setTime(audio.currentTime)
      frame = requestAnimationFrame(tick)
    }
    const onPlay = () => {
      setPlaying(true)
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(tick)
    }
    const onStop = () => {
      setPlaying(false)
      cancelAnimationFrame(frame)
      setTime(audio.currentTime)
    }
    const onSeek = () => setTime(audio.currentTime)
    audio.addEventListener('play', onPlay)
    audio.addEventListener('pause', onStop)
    audio.addEventListener('ended', onStop)
    audio.addEventListener('seeked', onSeek)
    return () => {
      cancelAnimationFrame(frame)
      audio.removeEventListener('play', onPlay)
      audio.removeEventListener('pause', onStop)
      audio.removeEventListener('ended', onStop)
      audio.removeEventListener('seeked', onSeek)
    }
  }, [])

  const toggle = useCallback(() => {
    const audio = audioRef.current
    if (!audio) return
    if (!audio.paused) {
      audio.pause()
      return
    }
    const { context } = connect(audio)
    void context.resume()
    void audio.play().catch(() => setPlaying(false))
  }, [connect])

  /** Move the playhead; playing goes on from there. */
  const seek = useCallback((t: number) => {
    const audio = audioRef.current
    if (!audio) return
    audio.currentTime = t
    setTime(t)
  }, [])

  const gainNode = useCallback(() => graph.current?.gain ?? null, [])

  return { audioRef, playing, time, toggle, seek, gainNode }
}
