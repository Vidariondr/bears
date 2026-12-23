import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { type Cut, gainAt, playFrom } from './cut'

/** The preview stream of a track (`GET /api/audio-editor/tracks/{id}/audio`): Range-capable, and
 * FLAC in place of AIFF. */
export function previewUrl(trackId: number, version = 0): string {
  // `version` counts the Trims saved since the page opened: a new URL so the browser doesn't
  // play its cached copy of the old audio.
  const url = `/api/audio-editor/tracks/${trackId}/audio`
  return version ? `${url}?v=${version}` : url
}

type Graph = { context: AudioContext; gain: GainNode }

/** The editor's player: the page's one `<audio>` element (render it with `audioRef`), routed
 * through a Web Audio gain node, playing `cut` as it will sound. Playback starts at the new start
 * (or the playhead, if inside the cut), stops at the new end, and the gain follows `gainAt` frame
 * by frame, so changes to the cut are heard while it plays. `time` is the playhead in track
 * seconds, updated every frame while playing. */
export function usePreview(cut: Cut) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const graph = useRef<Graph | null>(null)
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  // Read by the frame loop, so a cut changed while playing applies on the next frame.
  const cutRef = useRef(cut)
  useLayoutEffect(() => {
    cutRef.current = cut
  }, [cut])
  // Where an audition ("Play the start" / "Play the end") stops; null for plain Play.
  const until = useRef<number | null>(null)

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

  // Every frame while playing: keep inside the cut, stop at its end, set the gain; and the
  // playhead follows the element on any seek or stop.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return
    let frame = 0
    const tick = () => {
      const c = cutRef.current
      let t = audio.currentTime
      if (t < c.start) {
        audio.currentTime = t = c.start
      }
      if (t >= Math.min(c.end, until.current ?? Infinity)) {
        audio.pause()
        return
      }
      const g = graph.current
      if (g) g.gain.gain.setTargetAtTime(gainAt(c, t), g.context.currentTime, 0.005)
      setTime(t)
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
      until.current = null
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

  /** Play track time [from, stop) through the cut, `stop` null for up to the new end. */
  const playRange = useCallback(
    (from: number, stop: number | null) => {
      const audio = audioRef.current
      if (!audio) return
      const { context, gain } = connect(audio)
      gain.gain.cancelScheduledValues(context.currentTime)
      gain.gain.value = gainAt(cutRef.current, from)
      until.current = stop
      audio.currentTime = from
      setTime(from)
      void context.resume()
      void audio.play().catch(() => setPlaying(false))
    },
    [connect],
  )

  const toggle = useCallback(() => {
    const audio = audioRef.current
    if (!audio) return
    if (!audio.paused) audio.pause()
    else playRange(playFrom(cutRef.current, audio.currentTime), null)
  }, [playRange])

  /** Move the playhead; playing goes on from there (from the new start if it's before it). */
  const seek = useCallback((t: number) => {
    const audio = audioRef.current
    if (!audio) return
    audio.currentTime = t
    setTime(t)
  }, [])

  return { audioRef, playing, time, toggle, seek, playRange }
}
