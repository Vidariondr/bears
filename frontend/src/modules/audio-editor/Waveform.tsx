import { useEffect, useMemo, useRef, useState } from 'react'
import { tokenColor, useThemeKey } from './canvasColors'
import { type Cut, type CutField, gainAt } from './cut'
import { columns } from './peaks'
import { formatFade, formatTime, timeAt } from './time'

/** A close-up's box on the whole-track waveform: where it looks, dragged by `onMove(left)`. */
export type Box = { from: number; to: number; label: string; onMove: (left: number) => void }

type Fade = 'fadeIn' | 'fadeOut'

type Props = {
  peaks: Int8Array
  /** Track seconds shown, [from, to). */
  from: number
  to: number
  /** CSS pixels. */
  height: number
  label: string
  /** Drawn as it will sound (`gainAt`), the cut-away parts faded. */
  cut?: Cut
  /** "overview": the cut as thin markers, with the close-ups' `boxes` to drag. "close-up": the cut
   * points as thick lines with grip tabs and the fades as tinted stretches under the gain curve,
   * each with a knob, all dragged through `onDragCut`. */
  kind?: 'overview' | 'close-up'
  boxes?: readonly Box[]
  /** A cut point, or a fade's knob, dragged to track time `t` (not yet kept within anything). */
  onDragCut?: (field: CutField, t: number) => void
  /** Track seconds; drawn as a line when within [from, to]. */
  playhead?: number
  /** A click on the waveform (not on a handle, and a box press that didn't travel). */
  onSeek?: (t: number) => void
  className?: string
}

type Grab =
  | { kind: 'cut'; field: CutField }
  | { kind: 'box'; index: number; grabT: number; base: number; downX: number; moved: boolean }

const CLICK_SLOP = 4 // px a press on a box may wander and still count as a click (seek)
const BOX_GRIP_W = 12 // a box's edge grips
const BOX_GRIP_H = 34
const TAB_W = 14 // a cut line's grip tab, on the kept side
const TAB_H = 28
const GRAB = 12 // px either side of a cut line that grabs it
const KNOB_R = 8 // a fade's knob, on the gain curve's top
const KNOB_Y = KNOB_R + 3
const KNOB_GRAB = KNOB_R + 5
const LABEL: Record<CutField, string> = { start: 'Start', end: 'End', fadeIn: 'Fade in', fadeOut: 'Fade out' }
const isFade = (h: unknown): h is Fade => h === 'fadeIn' || h === 'fadeOut'

/** A stretch of the track's waveform on a canvas, in the colour tokens only, redrawn when it is
 * resized or the theme changes, with the cut, the playhead and click-to-seek. */
export function Waveform({
  peaks,
  from,
  to,
  height,
  label,
  cut,
  kind = 'overview',
  boxes = [],
  onDragCut,
  playhead,
  onSeek,
  className = '',
}: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [width, setWidth] = useState(0)
  const themeKey = useThemeKey()
  const drag = useRef<Grab | null>(null)
  // A cut point or fade knob, or a box by index, under the pointer / being dragged.
  const [hover, setHover] = useState<CutField | number | null>(null)
  const [dragging, setDragging] = useState<CutField | number | null>(null)
  const active = dragging ?? hover

  useEffect(() => {
    const el = canvas.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Worked out once per shape and theme, not on every playhead frame.
  const shape = useMemo(() => (width > 0 && to > from ? columns(peaks, from, to, width) : null), [peaks, from, to, width])
  const colors = useMemo(
    () => ({
      fg: tokenColor('fg'),
      line: tokenColor('line'),
      accent: tokenColor('accent'),
      accentFg: tokenColor('accent-fg'),
      raised: tokenColor('raised'),
      surface: tokenColor('surface'),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- themeKey is what changes the colours
    [themeKey],
  )

  const xOf = (t: number) => ((t - from) / (to - from)) * width
  const tOf = (x: number) => timeAt(x, width, from, to)
  const knobX = (f: Fade) => (cut ? xOf(f === 'fadeIn' ? cut.start + cut.fadeIn : cut.end - cut.fadeOut) : 0)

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
    const x = (t: number) => ((t - from) / (to - from)) * width
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
    g.clearRect(0, 0, width, height)
    const mid = height / 2
    const scale = mid * 0.92
    // Inside the cut: drawn as it will sound (a fade shrinks it); outside: faint, full size.
    for (let px = 0; px < width; px++) {
      const t = from + ((px + 0.5) / width) * (to - from)
      const inside = !cut || (t >= cut.start && t <= cut.end)
      const a = cut && inside ? gainAt(cut, t) : 1
      const lo = shape[px * 2] * scale
      const hi = shape[px * 2 + 1] * scale
      g.fillStyle = inside ? colors.fg : colors.line
      g.globalAlpha = inside ? 0.8 : 1
      g.fillRect(px, mid - hi * a, 1, Math.max(1, (hi - lo) * a))
    }
    g.globalAlpha = 1
    if (cut) {
      // The cut-away parts, veiled.
      g.fillStyle = colors.surface
      g.globalAlpha = 0.45
      if (cut.start > from) g.fillRect(0, 0, x(cut.start), height)
      if (cut.end < to) g.fillRect(x(cut.end), 0, width - x(cut.end), height)
      g.globalAlpha = 1
    }
    if (cut && kind === 'overview') {
      g.fillStyle = colors.accent
      for (const t of [cut.start, cut.end]) g.fillRect(Math.min(width - 2, Math.max(0, x(t) - 1)), 0, 2, height)
    }
    // The close-ups' boxes: dragged from anywhere inside; the edge grips show they move.
    boxes.forEach((b, i) => {
      const x0 = x(b.from)
      const x1 = x(b.to)
      const on = active === i
      g.fillStyle = colors.fg
      g.globalAlpha = on ? 0.1 : 0.05
      g.fillRect(x0, 0, x1 - x0, height)
      g.globalAlpha = on ? 0.9 : 0.55
      g.strokeStyle = colors.fg
      g.lineWidth = on ? 2 : 1.5
      g.strokeRect(x0 + 1, 1, x1 - x0 - 2, height - 2)
      g.globalAlpha = 1
      g.font = '600 10px system-ui, sans-serif'
      g.fillStyle = colors.fg
      const tw = g.measureText(b.label).width
      // Start's label to the left, End's to the right, so two boxes over a short track both read.
      if (tw < x1 - x0 - 2 * BOX_GRIP_W - 8) {
        g.fillText(b.label, i === 0 ? x0 + BOX_GRIP_W + 4 : x1 - BOX_GRIP_W - 4 - tw, 13)
      }
      for (const edge of [x0, x1]) {
        const gw = on ? BOX_GRIP_W + 2 : BOX_GRIP_W
        const gh = Math.min(height - 6, on ? BOX_GRIP_H + 4 : BOX_GRIP_H)
        const gx = Math.max(0, Math.min(width - gw, edge - gw / 2))
        const gy = mid - gh / 2
        g.fillStyle = colors.fg
        g.beginPath()
        g.roundRect(gx, gy, gw, gh, 4)
        g.fill()
        g.strokeStyle = colors.raised
        g.lineWidth = 1
        for (const dx of [-2, 2]) {
          g.beginPath()
          g.moveTo(gx + gw / 2 + dx, mid - gh / 4)
          g.lineTo(gx + gw / 2 + dx, mid + gh / 4)
          g.stroke()
        }
      }
    })
    if (cut && kind === 'close-up') {
      // The fades tinted, and the gain curve over the cut (its top is where the knobs sit).
      g.fillStyle = colors.accent
      g.globalAlpha = 0.16
      if (cut.fadeIn > 0) g.fillRect(x(cut.start), 0, x(cut.start + cut.fadeIn) - x(cut.start), height)
      if (cut.fadeOut > 0) g.fillRect(x(cut.end - cut.fadeOut), 0, x(cut.end) - x(cut.end - cut.fadeOut), height)
      g.globalAlpha = 1
      const x0 = Math.max(0, Math.floor(x(cut.start)))
      const x1 = Math.min(width, Math.ceil(x(cut.end)))
      if (x1 > x0) {
        g.strokeStyle = colors.accent
        g.lineWidth = 2
        g.beginPath()
        for (let px = x0; px <= x1; px++) {
          const t = Math.min(cut.end, Math.max(cut.start, from + (px / width) * (to - from)))
          const y = height - 2 - gainAt(cut, t) * (height - 2 - KNOB_Y)
          if (px === x0) g.moveTo(px, y)
          else g.lineTo(px, y)
        }
        g.stroke()
      }
    }
    if (playhead !== undefined && playhead >= from && playhead <= to) {
      g.fillStyle = colors.fg
      g.fillRect(Math.min(width - 2, Math.max(0, x(playhead) - 1)), 0, 2, height)
    }
    if (cut && kind === 'close-up') {
      // The cut points: a thick line with a grip tab on the kept side.
      for (const edge of ['start', 'end'] as const) {
        const cx = x(cut[edge])
        if (cx < -TAB_W || cx > width + TAB_W) continue
        const on = active === edge
        g.fillStyle = colors.accent
        g.fillRect(cx - (on ? 2 : 1.5), 0, on ? 4 : 3, height)
        const tw = on ? TAB_W + 2 : TAB_W
        const th = Math.min(height - 4, on ? TAB_H + 4 : TAB_H)
        const tx = edge === 'start' ? cx : cx - tw
        const ty = mid - th / 2
        g.beginPath()
        g.roundRect(tx, ty, tw, th, edge === 'start' ? [0, 4, 4, 0] : [4, 0, 0, 4])
        g.fill()
        g.strokeStyle = colors.accentFg
        g.globalAlpha = 0.6
        g.lineWidth = 1
        for (const dx of [-2.5, 2.5]) {
          g.beginPath()
          g.moveTo(tx + tw / 2 + dx, mid - th / 4)
          g.lineTo(tx + tw / 2 + dx, mid + th / 4)
          g.stroke()
        }
        g.globalAlpha = 1
      }
      // The fades' knobs, with an arrow the way that lengthens the fade.
      for (const f of ['fadeIn', 'fadeOut'] as const) {
        const kx = x(f === 'fadeIn' ? cut.start + cut.fadeIn : cut.end - cut.fadeOut)
        if (kx < -KNOB_R || kx > width + KNOB_R) continue
        g.beginPath()
        g.arc(kx, KNOB_Y, active === f ? KNOB_R + 2 : KNOB_R, 0, Math.PI * 2)
        g.fillStyle = colors.accent
        g.fill()
        g.lineWidth = 2
        g.strokeStyle = colors.raised
        g.stroke()
        const d = f === 'fadeIn' ? 1 : -1
        g.fillStyle = colors.accentFg
        g.beginPath()
        g.moveTo(kx + d * 4, KNOB_Y)
        g.lineTo(kx - d * 2, KNOB_Y - 3.5)
        g.lineTo(kx - d * 2, KNOB_Y + 3.5)
        g.fill()
      }
      // The value of the cut point or fade under the pointer / being dragged.
      if (active !== null && typeof active !== 'number') {
        const fade = isFade(active)
        const text = `${LABEL[active]} ${fade ? formatFade(cut[active]) : formatTime(cut[active])}`
        g.font = '600 12px system-ui, sans-serif'
        const lw = g.measureText(text).width + 10
        const cx = fade
          ? x(active === 'fadeIn' ? cut.start + cut.fadeIn : cut.end - cut.fadeOut)
          : x(cut[active])
        const gap = fade ? KNOB_R + 6 : TAB_W + 4
        const right = active === 'start' || active === 'fadeIn'
        const lx = Math.max(2, Math.min(width - lw - 2, right ? cx + gap : cx - gap - lw))
        const ly = fade ? KNOB_Y + KNOB_R + 4 : height - 22
        g.fillStyle = colors.fg
        g.beginPath()
        g.roundRect(lx, ly, lw, 18, 4)
        g.fill()
        g.fillStyle = colors.raised
        g.fillText(text, lx + 5, ly + 13)
      }
    }
  }, [shape, width, height, colors, playhead, from, to, cut, kind, boxes, active])

  // A box is grabbed anywhere inside it; where two overlap, the one whose middle is nearer.
  const hitBox = (px: number): number | null => {
    let best: number | null = null
    let dist = Infinity
    boxes.forEach((b, i) => {
      if (px < xOf(b.from) - BOX_GRIP_W / 2 || px > xOf(b.to) + BOX_GRIP_W / 2) return
      const d = Math.abs((xOf(b.from) + xOf(b.to)) / 2 - px)
      if (d < dist) [best, dist] = [i, d]
    })
    return best
  }

  // A fade's knob comes first (it sits on a cut line while the fade is 0); then a cut line,
  // grabbed anywhere along it, a little further on its tab's side.
  const hitCut = (px: number, py: number): CutField | null => {
    if (!cut || kind !== 'close-up' || !onDragCut) return null
    const knob = (['fadeIn', 'fadeOut'] as const)
      .map((f) => ({ f, d: Math.hypot(knobX(f) - px, KNOB_Y - py) }))
      .filter((k) => k.d <= KNOB_GRAB)
      .sort((a, b) => a.d - b.d)[0]
    if (knob) return knob.f
    const xs = xOf(cut.start)
    const xe = xOf(cut.end)
    const inStart = px >= xs - GRAB && px <= xs + TAB_W + 4
    const inEnd = px <= xe + GRAB && px >= xe - TAB_W - 4
    if (inStart && (!inEnd || Math.abs(xs - px) <= Math.abs(xe - px))) return 'start'
    return inEnd ? 'end' : null
  }

  const hit = (e: React.PointerEvent<HTMLCanvasElement>): CutField | number | null => {
    const r = e.currentTarget.getBoundingClientRect()
    const px = e.clientX - r.left
    return kind === 'overview' ? hitBox(px) : hitCut(px, e.clientY - r.top)
  }

  const localX = (e: React.PointerEvent<HTMLCanvasElement>) => e.clientX - e.currentTarget.getBoundingClientRect().left

  const onPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (e.button !== 0) return
    const px = localX(e)
    const h = hit(e)
    if (h === null) {
      onSeek?.(tOf(px))
      return
    }
    // A box only starts moving once the pointer travels; a plain click on it seeks.
    if (typeof h === 'number') {
      drag.current = { kind: 'box', index: h, grabT: tOf(px), base: boxes[h].from, downX: px, moved: false }
    } else {
      drag.current = { kind: 'cut', field: h }
      setDragging(h)
    }
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  const onPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const px = localX(e)
    const d = drag.current
    if (!d) {
      setHover(hit(e))
      return
    }
    if (d.kind === 'cut') {
      onDragCut?.(d.field, tOf(px))
      return
    }
    if (!d.moved && Math.abs(px - d.downX) < CLICK_SLOP) return
    if (!d.moved) setDragging(d.index)
    d.moved = true
    // Unclamped: the box may follow the pointer past the waveform's ends, then stop there.
    boxes[d.index].onMove(d.base + (from + (px / width) * (to - from)) - d.grabT)
  }

  const onPointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const d = drag.current
    if (d?.kind === 'box' && !d.moved) onSeek?.(tOf(localX(e)))
    drag.current = null
    setDragging(null)
  }

  const interactive = kind === 'overview' ? boxes.length > 0 : !!onDragCut
  const cursor = dragging !== null ? 'cursor-grabbing' : hover !== null ? 'cursor-grab' : onSeek ? 'cursor-pointer' : ''

  return (
    <canvas
      ref={canvas}
      role="img"
      aria-label={label}
      style={{ height }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onPointerLeave={() => drag.current === null && setHover(null)}
      className={`block w-full rounded border border-line bg-raised ${interactive ? 'touch-pan-y' : ''} ${cursor} ${className}`}
    />
  )
}
