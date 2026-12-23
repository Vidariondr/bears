import { useEffect, useRef, useState } from 'react'
import { tokenColor, useThemeKey } from './canvasColors'
import { columns } from './peaks'

type Props = {
  peaks: Int8Array
  /** Track seconds shown, [from, to). */
  from: number
  to: number
  /** CSS pixels. */
  height: number
  label: string
  className?: string
}

/** A stretch of the track's waveform on a canvas, in the colour tokens only, redrawn when it is
 * resized or the theme changes. */
export function Waveform({ peaks, from, to, height, label, className = '' }: Props) {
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

  useEffect(() => {
    const el = canvas.current
    if (!el || width <= 0 || to <= from) return
    const dpr = window.devicePixelRatio || 1
    el.width = Math.round(width * dpr)
    el.height = Math.round(height * dpr)
    const g = el.getContext('2d')
    if (!g) return
    g.scale(dpr, dpr)
    g.clearRect(0, 0, width, height)
    g.fillStyle = tokenColor('fg')
    g.globalAlpha = 0.8
    const p = columns(peaks, from, to, width)
    const mid = height / 2
    const scale = mid * 0.92
    for (let x = 0; x < width; x++) {
      const lo = p[x * 2] * scale
      const hi = p[x * 2 + 1] * scale
      g.fillRect(x, mid - hi, 1, Math.max(1, hi - lo))
    }
    g.globalAlpha = 1
  }, [peaks, from, to, width, height, themeKey])

  return (
    <canvas
      ref={canvas}
      role="img"
      aria-label={label}
      style={{ height }}
      className={`block w-full rounded border border-line bg-raised ${className}`}
    />
  )
}
