/** The Trim's cut, in track seconds: what is kept (`start`..`end`) and the fades inside it.
 * Rules (the spec's "cut rules", checked again by the backend on save): `0 ≤ start`,
 * `end ≤ length`, `end − start ≥ MIN_LENGTH`, `fadeIn + fadeOut ≤ end − start`. Everything here
 * keeps a cut within them, so the user never meets an error. */
export type Cut = { start: number; end: number; fadeIn: number; fadeOut: number }

export type CutField = keyof Cut

/** The shortest result a Trim may leave, in seconds. */
export const MIN_LENGTH = 1

/** The cut that keeps the whole track: where the editor opens, and what Reset goes back to. */
export function wholeTrack(length: number): Cut {
  return { start: 0, end: length, fadeIn: 0, fadeOut: 0 }
}

/** Whether the cut differs from the whole track (Reset and the leave-warning show then). */
export function isChanged(cut: Cut, length: number): boolean {
  return cut.start !== 0 || cut.end !== length || cut.fadeIn !== 0 || cut.fadeOut !== 0
}

/** The gain at track time `t`: 0 outside the cut, quarter-sine fades (ffmpeg's `qsin`) inside.
 * The preview plays through it and the waveforms are drawn by it. */
export function gainAt(cut: Cut, t: number): number {
  if (t < cut.start || t > cut.end) return 0
  let g = 1
  if (cut.fadeIn > 0 && t < cut.start + cut.fadeIn) g *= Math.sin(((t - cut.start) / cut.fadeIn) * (Math.PI / 2))
  if (cut.fadeOut > 0 && t > cut.end - cut.fadeOut) g *= Math.sin(((cut.end - t) / cut.fadeOut) * (Math.PI / 2))
  return g
}

/** Play starts at the playhead when it's inside the cut (and not at its very end), else at the
 * new start. */
export function playFrom(cut: Cut, playhead: number): number {
  return playhead >= cut.start && playhead < cut.end - 0.05 ? playhead : cut.start
}

/** Seconds "Play the start" / "Play the end" play. */
export const AUDITION = 5

/** What "Play the start" (from the new start) or "Play the end" (up to the new end) plays. */
export function audition(cut: Cut, edge: 'start' | 'end'): { from: number; until: number } {
  return edge === 'start'
    ? { from: cut.start, until: Math.min(cut.end, cut.start + AUDITION) }
    : { from: Math.max(cut.start, cut.end - AUDITION), until: cut.end }
}

/** The cut with one value set (typed, nudged or dragged), kept within the rules. */
export function setField(cut: Cut, field: CutField, value: number, length: number): Cut {
  const v = ms(value)
  const kept = cut.end - cut.start
  switch (field) {
    case 'start':
      return fitFades({ ...cut, start: clamp(v, 0, ms(cut.end - MIN_LENGTH)) }, 'fadeIn')
    case 'end':
      return fitFades({ ...cut, end: clamp(v, ms(cut.start + MIN_LENGTH), length) }, 'fadeOut')
    case 'fadeIn':
      return { ...cut, fadeIn: clamp(v, 0, ms(kept - cut.fadeOut)) }
    case 'fadeOut':
      return { ...cut, fadeOut: clamp(v, 0, ms(kept - cut.fadeIn)) }
  }
}

/** Both cut points moved at once (Trim silence's suggestion), kept within the rules; the fades
 * stay, the fade-in giving way first if they no longer fit. */
export function trimTo(cut: Cut, start: number, end: number, length: number): Cut {
  const s = clamp(ms(start), 0, Math.max(0, ms(length - MIN_LENGTH)))
  // The track's own end stays exact (unrounded), so a whole-track suggestion counts as no change.
  const e = end >= length ? length : clamp(ms(end), ms(s + MIN_LENGTH), length)
  return fitFades({ ...cut, start: s, end: e }, 'fadeIn')
}

/** Track seconds a close-up shows, [from, to]. */
export type CloseUpWindow = { from: number; to: number }

/** A cut point dragged in a close-up to track time `t`: it stops at the close-up's edges, so it
 * never goes out of sight, and at the rules. */
export function dragCutPoint(cut: Cut, edge: 'start' | 'end', t: number, view: CloseUpWindow, length: number): Cut {
  return setField(cut, edge, clamp(t, view.from, view.to), length)
}

/** A fade's knob dragged in a close-up to track time `t`: the fade in runs from the start to it,
 * the fade out from it to the end. It stops at the close-up's edges and leaves room for the
 * other fade. */
export function dragFade(cut: Cut, fade: 'fadeIn' | 'fadeOut', t: number, view: CloseUpWindow, length: number): Cut {
  const at = clamp(t, view.from, view.to)
  return setField(cut, fade, fade === 'fadeIn' ? at - cut.start : cut.end - at, length)
}

/** Seconds a close-up shows: 10, or the whole of a shorter track. */
export const CLOSE_UP = 10

export function closeUpWidth(length: number): number {
  return Math.min(CLOSE_UP, length)
}

/** Where the Start and End close-ups look: each box's left edge in track seconds (its window is
 * `[left, left + closeUpWidth(length)]`). They move only when their box is dragged, when a
 * new cut is set (Reset, Trim silence, Save re-centre both with `centredBoxes`), or when a typed
 * or nudged cut point lands outside its box (`typeField` re-centres that one). */
export type Boxes = { start: number; end: number }

export function boxWindow(boxes: Boxes, edge: 'start' | 'end', length: number): CloseUpWindow {
  return { from: boxes[edge], to: boxes[edge] + closeUpWidth(length) }
}

/** Both boxes centred on their cut points, kept inside the track. */
export function centredBoxes(cut: Cut, length: number): Boxes {
  const half = closeUpWidth(length) / 2
  return { start: placeBox(cut.start - half, length), end: placeBox(cut.end - half, length) }
}

/** A value typed (or nudged) in a field: `setField`, and a Start or End that lands outside its
 * close-up re-centres that close-up on it, so the cut line and its fade knob stay in view. A
 * value inside the window, a fade length and the other box leave the boxes where they are. */
export function typeField(
  cut: Cut,
  boxes: Boxes,
  field: CutField,
  value: number,
  length: number,
): { cut: Cut; boxes: Boxes } {
  const next = setField(cut, field, value, length)
  if (field !== 'start' && field !== 'end') return { cut: next, boxes }
  const view = boxWindow(boxes, field, length)
  if (next[field] >= view.from && next[field] <= view.to) return { cut: next, boxes }
  return { cut: next, boxes: { ...boxes, [field]: placeBox(next[field] - closeUpWidth(length) / 2, length) } }
}

function placeBox(left: number, length: number): number {
  return clamp(left, 0, length - closeUpWidth(length))
}

/** A box dragged so its left edge is at `left`: its cut point moves by exactly as much, so the
 * two never come apart. The box stops where its cut point has to (the track's ends, the 1 s
 * minimum), and the Start box can't pass the End box. */
export function moveBox(
  cut: Cut,
  boxes: Boxes,
  edge: 'start' | 'end',
  left: number,
  length: number,
): { cut: Cut; boxes: Boxes } {
  let delta = placeBox(left, length) - boxes[edge]
  if (edge === 'start') {
    delta = Math.min(delta, cut.end - MIN_LENGTH - cut.start, boxes.end - boxes.start)
    delta = Math.max(delta, -cut.start)
  } else {
    delta = Math.max(delta, cut.start + MIN_LENGTH - cut.end, boxes.start - boxes.end)
    delta = Math.min(delta, length - cut.end)
  }
  const moved = { ...cut, [edge]: ms(cut[edge] + delta) }
  return {
    cut: fitFades(moved, edge === 'start' ? 'fadeIn' : 'fadeOut'),
    boxes: { ...boxes, [edge]: boxes[edge] + delta },
  }
}

/** The fades shortened, if they must be, to fit what's kept: `first` gives way first (the fade
 * beside the cut point that moved). */
export function fitFades(cut: Cut, first: 'fadeIn' | 'fadeOut'): Cut {
  const other = first === 'fadeIn' ? 'fadeOut' : 'fadeIn'
  const kept = cut.end - cut.start
  const keep = Math.min(cut[other], kept)
  return { ...cut, [other]: keep, [first]: Math.max(0, Math.min(cut[first], ms(kept - keep))) }
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v))
}

/** To the millisecond: nudges of 0.1 s add up without float drift. */
function ms(v: number): number {
  return Math.round(v * 1000) / 1000
}
