import { useEffect, useMemo, useRef, useState } from 'react'
import { tokenColor, useThemeKey } from './canvasColors'
import { columns } from './peaks'
import { timeAt } from './time'

type Props = {
  peaks: Int8Array
  /** Track seconds shown, [from, to). */
  from: number
  to: number
  /** CSS pixels. */
  height: number
  label: string
  /** Track seconds; drawn as a line when within [from, to]. */
  playhead?: number
  /** A click on the waveform, as the track time under the pointer. */
  onSeek?: (t: number) => void
  className?: string
}

/** A stretch of the track's waveform on a canvas, in the colour tokens only, redrawn when it is
 * resized or the theme changes, with the playhead and click-to-seek. */
export function Waveform({ peaks, from, to, height, label, playhead, onSeek, className = '' }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [width, setWidth] = useState(0)
  const themeKey = useThemeKey()

  useEffect(() => {
    const el = canvas.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Worked out once per shape and theme, not on every playhead frame.
  const shape = useMemo(() => (width > 0 && to > from ? columns(peaks, from, to, width) : null), [peaks, from, to, width])
  // eslint-disable-next-line react-hooks/exhaustive-deps -- themeKey is what changes the colours
  const fg = useMemo(() => tokenColor('fg'), [themeKey])

  useEffect(() => {
    const el = canvas.current
    if (!el || !shape) return
    const dpr = window.devicePixelRatio || 1
    const w = Math.round(width * dpr)
    const h = Math.round(height * dpr)
    if (el.width !== w) el.width = w
    if (el.height !== h) el.height = h
    const g = el.getContext('2d')
    if (!g) return
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
    g.clearRect(0, 0, width, height)
    g.fillStyle = fg
    g.globalAlpha = 0.8
    const mid = height / 2
    const scale = mid * 0.92
    for (let x = 0; x < width; x++) {
      const lo = shape[x * 2] * scale
      const hi = shape[x * 2 + 1] * scale
      g.fillRect(x, mid - hi, 1, Math.max(1, hi - lo))
    }
    g.globalAlpha = 1
    if (playhead !== undefined && playhead >= from && playhead <= to) {
      const x = ((playhead - from) / (to - from)) * width
      g.fillRect(Math.min(width - 2, Math.max(0, x - 1)), 0, 2, height)
    }
  }, [shape, width, height, fg, playhead, from, to])

  const click = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!onSeek) return
    const box = e.currentTarget.getBoundingClientRect()
    onSeek(timeAt(e.clientX - box.left, box.width, from, to))
  }

  return (
    <canvas
      ref={canvas}
      role="img"
      aria-label={label}
      style={{ height }}
      onClick={click}
      className={`block w-full rounded border border-line bg-raised ${onSeek ? 'cursor-pointer' : ''} ${className}`}
    />
  )
}
