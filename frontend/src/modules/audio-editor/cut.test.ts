import { describe, expect, it } from 'vitest'
import {
  audition,
  centredBoxes,
  closeUpWidth,
  dragCutPoint,
  dragFade,
  gainAt,
  isChanged,
  moveBox,
  playFrom,
  setField,
  trimTo,
  typeField,
  wholeTrack,
} from './cut'

const LENGTH = 60

describe('setField', () => {
  it('sets the start anywhere from 0 to 1 s before the end', () => {
    const cut = { start: 0, end: 50, fadeIn: 0, fadeOut: 0 }
    expect(setField(cut, 'start', 12.5, LENGTH).start).toBe(12.5)
    expect(setField(cut, 'start', -3, LENGTH).start).toBe(0)
    expect(setField(cut, 'start', 49.5, LENGTH).start).toBe(49)
  })

  it('sets the end anywhere from 1 s after the start to the track end', () => {
    const cut = { start: 10, end: 60, fadeIn: 0, fadeOut: 0 }
    expect(setField(cut, 'end', 42.25, LENGTH).end).toBe(42.25)
    expect(setField(cut, 'end', 75, LENGTH).end).toBe(60)
    expect(setField(cut, 'end', 10.4, LENGTH).end).toBe(11)
  })

  it('keeps each fade within what the other leaves', () => {
    const cut = { start: 10, end: 20, fadeIn: 0, fadeOut: 4 }
    expect(setField(cut, 'fadeIn', 3, LENGTH).fadeIn).toBe(3)
    expect(setField(cut, 'fadeIn', 8, LENGTH).fadeIn).toBe(6)
    expect(setField(cut, 'fadeIn', -1, LENGTH).fadeIn).toBe(0)
    expect(setField({ ...cut, fadeIn: 7 }, 'fadeOut', 5, LENGTH).fadeOut).toBe(3)
  })

  it('shortens the fades when a cut point leaves less room for them', () => {
    const cut = { start: 0, end: 10, fadeIn: 3, fadeOut: 4 }
    expect(setField(cut, 'start', 5, LENGTH)).toEqual({ start: 5, end: 10, fadeIn: 1, fadeOut: 4 })
    expect(setField(cut, 'end', 5, LENGTH)).toEqual({ start: 0, end: 5, fadeIn: 3, fadeOut: 2 })
  })

  it("doesn't drift from repeated 0.1 s nudges", () => {
    let cut = wholeTrack(LENGTH)
    for (let i = 0; i < 3; i++) cut = setField(cut, 'start', cut.start + 0.1, LENGTH)
    expect(cut.start).toBe(0.3)
  })
})

describe('wholeTrack', () => {
  it('keeps the whole track, without fades', () => {
    expect(wholeTrack(LENGTH)).toEqual({ start: 0, end: 60, fadeIn: 0, fadeOut: 0 })
  })
})

describe('isChanged', () => {
  it('is false for the whole track, true once anything moved', () => {
    expect(isChanged(wholeTrack(LENGTH), LENGTH)).toBe(false)
    expect(isChanged({ ...wholeTrack(LENGTH), start: 0.1 }, LENGTH)).toBe(true)
    expect(isChanged({ ...wholeTrack(LENGTH), end: 59.9 }, LENGTH)).toBe(true)
    expect(isChanged({ ...wholeTrack(LENGTH), fadeOut: 2 }, LENGTH)).toBe(true)
  })
})

describe('gainAt', () => {
  it('is silent outside the cut and full inside it', () => {
    const cut = { start: 10, end: 20, fadeIn: 0, fadeOut: 0 }
    expect(gainAt(cut, 9.9)).toBe(0)
    expect(gainAt(cut, 20.1)).toBe(0)
    expect(gainAt(cut, 10)).toBe(1)
    expect(gainAt(cut, 15)).toBe(1)
  })

  it('follows a quarter sine through the fades', () => {
    const cut = { start: 10, end: 20, fadeIn: 2, fadeOut: 4 }
    expect(gainAt(cut, 10)).toBe(0)
    expect(gainAt(cut, 11)).toBeCloseTo(0.7071, 4)
    expect(gainAt(cut, 12)).toBe(1)
    expect(gainAt(cut, 18)).toBeCloseTo(0.7071, 4)
    expect(gainAt(cut, 20)).toBe(0)
  })
})

describe('playFrom', () => {
  const cut = { start: 10, end: 20, fadeIn: 0, fadeOut: 0 }

  it('plays from the playhead when it is inside the cut', () => {
    expect(playFrom(cut, 14)).toBe(14)
  })

  it('plays from the new start otherwise', () => {
    expect(playFrom(cut, 3)).toBe(10)
    expect(playFrom(cut, 20)).toBe(10)
    expect(playFrom(cut, 25)).toBe(10)
  })
})

describe('audition', () => {
  it('plays about 5 s from the new start, or up to the new end', () => {
    const cut = { start: 10, end: 40, fadeIn: 0, fadeOut: 0 }
    expect(audition(cut, 'start')).toEqual({ from: 10, until: 15 })
    expect(audition(cut, 'end')).toEqual({ from: 35, until: 40 })
  })

  it('stays inside a cut shorter than that', () => {
    const cut = { start: 10, end: 13, fadeIn: 0, fadeOut: 0 }
    expect(audition(cut, 'start')).toEqual({ from: 10, until: 13 })
    expect(audition(cut, 'end')).toEqual({ from: 10, until: 13 })
  })
})

describe('dragCutPoint', () => {
  const window = { from: 20, to: 30 }

  it('puts the cut point under the pointer', () => {
    expect(dragCutPoint(wholeTrack(LENGTH), 'start', 24.5, window, LENGTH).start).toBe(24.5)
  })

  it('stops at the edges of what the close-up shows', () => {
    expect(dragCutPoint(wholeTrack(LENGTH), 'start', 12, window, LENGTH).start).toBe(20)
    expect(dragCutPoint(wholeTrack(LENGTH), 'end', 33, window, LENGTH).end).toBe(30)
  })

  it('keeps the 1 s minimum', () => {
    const cut = { start: 0, end: 25, fadeIn: 0, fadeOut: 0 }
    expect(dragCutPoint(cut, 'start', 29, window, LENGTH).start).toBe(24)
  })
})

describe('dragFade', () => {
  const window = { from: 15, to: 25 }
  const cut = { start: 18, end: 40, fadeIn: 0, fadeOut: 0 }

  it('lengthens a fade in to the pointer, a fade out back from the end', () => {
    expect(dragFade(cut, 'fadeIn', 21, window, LENGTH).fadeIn).toBe(3)
    expect(dragFade(cut, 'fadeOut', 36.5, { from: 35, to: 45 }, LENGTH).fadeOut).toBe(3.5)
  })

  it('stops at the edges of what the close-up shows', () => {
    expect(dragFade(cut, 'fadeIn', 31, window, LENGTH).fadeIn).toBe(7)
  })

  it('never goes below nothing', () => {
    expect(dragFade({ ...cut, fadeIn: 2 }, 'fadeIn', 16, window, LENGTH).fadeIn).toBe(0)
  })

  it('leaves room for the other fade', () => {
    const short = { start: 18, end: 22, fadeIn: 0, fadeOut: 3 }
    expect(dragFade(short, 'fadeIn', 24, window, LENGTH)).toEqual({ ...short, fadeIn: 1 })
  })
})

describe('close-up boxes', () => {
  it('show 10 s, or the whole of a shorter track', () => {
    expect(closeUpWidth(LENGTH)).toBe(10)
    expect(closeUpWidth(6)).toBe(6)
  })

  it('start centred on the cut points, inside the track', () => {
    expect(centredBoxes({ start: 20, end: 40, fadeIn: 0, fadeOut: 0 }, LENGTH)).toEqual({ start: 15, end: 35 })
    expect(centredBoxes(wholeTrack(LENGTH), LENGTH)).toEqual({ start: 0, end: 50 })
    expect(centredBoxes(wholeTrack(6), 6)).toEqual({ start: 0, end: 0 })
  })
})

describe('moveBox', () => {
  const cut = { start: 20, end: 40, fadeIn: 0, fadeOut: 0 }
  const boxes = { start: 15, end: 35 }

  it('moves the cut point by exactly as much as the box', () => {
    expect(moveBox(cut, boxes, 'start', 18.5, LENGTH)).toEqual({
      cut: { ...cut, start: 23.5 },
      boxes: { start: 18.5, end: 35 },
    })
    expect(moveBox(cut, boxes, 'end', 41, LENGTH)).toEqual({ cut: { ...cut, end: 46 }, boxes: { start: 15, end: 41 } })
  })

  it('stops the box where its cut point reaches the track end', () => {
    const near = { start: 3, end: 58, fadeIn: 0, fadeOut: 0 }
    expect(moveBox(near, { start: 10, end: 45 }, 'start', 0, LENGTH)).toEqual({
      cut: { ...near, start: 0 },
      boxes: { start: 7, end: 45 },
    })
    expect(moveBox(near, { start: 10, end: 45 }, 'end', 50, LENGTH)).toEqual({
      cut: { ...near, end: 60 },
      boxes: { start: 10, end: 47 },
    })
  })

  it('keeps the box inside the track', () => {
    expect(moveBox(cut, boxes, 'start', -4, LENGTH).boxes.start).toBe(0)
    expect(moveBox(cut, boxes, 'end', 70, LENGTH).boxes.end).toBe(50)
  })

  it('stops the box where the cut would get shorter than 1 s', () => {
    expect(moveBox(cut, { start: 0, end: 40 }, 'start', 30, LENGTH)).toEqual({
      cut: { ...cut, start: 39 },
      boxes: { start: 19, end: 40 },
    })
    expect(moveBox(cut, { start: 0, end: 50 }, 'end', 10, LENGTH)).toEqual({
      cut: { ...cut, end: 21 },
      boxes: { start: 0, end: 31 },
    })
  })

  it('never lets the Start box pass the End box', () => {
    const close = { start: 15, end: 30 }
    expect(moveBox(cut, close, 'start', 45, LENGTH)).toEqual({ cut: { ...cut, start: 35 }, boxes: { start: 30, end: 30 } })
    expect(moveBox(cut, close, 'end', 0, LENGTH)).toEqual({ cut: { ...cut, end: 25 }, boxes: { start: 15, end: 15 } })
  })

  it('shortens a fade the moved cut point leaves no room for', () => {
    const faded = { start: 20, end: 40, fadeIn: 2, fadeOut: 17 }
    expect(moveBox(faded, boxes, 'start', 17, LENGTH).cut).toEqual({ start: 22, end: 40, fadeIn: 1, fadeOut: 17 })
  })
})

describe('trimTo (Trim silence)', () => {
  it('moves both cut points to the suggestion', () => {
    const cut = { start: 0, end: 60, fadeIn: 0, fadeOut: 0 }
    expect(trimTo(cut, 0.95, 57.05, LENGTH)).toEqual({ start: 0.95, end: 57.05, fadeIn: 0, fadeOut: 0 })
  })

  it('gives back the whole track, unchanged, when the suggestion is the whole track', () => {
    const length = 6.0342857
    const cut = { start: 1.5, end: length, fadeIn: 0, fadeOut: 0 }
    expect(isChanged(trimTo(cut, 0, length, length), length)).toBe(false)
  })

  it('works even when the suggestion lies beyond the current cut', () => {
    const cut = { start: 0, end: 5, fadeIn: 0, fadeOut: 0 }
    expect(trimTo(cut, 10, 50, LENGTH)).toMatchObject({ start: 10, end: 50 })
  })

  it('keeps the fades, shortened only if they no longer fit', () => {
    expect(trimTo({ start: 0, end: 60, fadeIn: 2, fadeOut: 3 }, 1, 59, LENGTH)).toMatchObject({ fadeIn: 2, fadeOut: 3 })
    expect(trimTo({ start: 0, end: 60, fadeIn: 2, fadeOut: 3 }, 30, 34, LENGTH)).toMatchObject({ fadeIn: 1, fadeOut: 3 })
  })

  it('keeps the result at least 1 s long and within the track', () => {
    const cut = { start: 0, end: 60, fadeIn: 0, fadeOut: 0 }
    expect(trimTo(cut, 30, 30.4, LENGTH)).toMatchObject({ start: 30, end: 31 })
    expect(trimTo(cut, 59.8, 61, LENGTH)).toMatchObject({ start: 59, end: 60 })
    expect(trimTo(cut, -1, 70, LENGTH)).toMatchObject({ start: 0, end: 60 })
  })
})

describe('typeField (a typed or nudged value)', () => {
  const FOUR_MINUTES = 240
  const opened = wholeTrack(FOUR_MINUTES)
  const openedBoxes = centredBoxes(opened, FOUR_MINUTES) // 0–10 and 230–240

  it('re-centres the Start close-up on a start typed outside it, leaving the End box', () => {
    expect(typeField(opened, openedBoxes, 'start', 30, FOUR_MINUTES)).toEqual({
      cut: { ...opened, start: 30 },
      boxes: { start: 25, end: 230 },
    })
  })

  it('re-centres the End close-up on an end typed outside it, leaving the Start box', () => {
    expect(typeField(opened, openedBoxes, 'end', 90, FOUR_MINUTES)).toEqual({
      cut: { ...opened, end: 90 },
      boxes: { start: 0, end: 85 },
    })
  })

  it('leaves the box where it is for a nudge that stays inside its window', () => {
    const cut = { ...opened, start: 30 }
    const boxes = { start: 25, end: 230 }
    expect(typeField(cut, boxes, 'start', 34.9, FOUR_MINUTES).boxes).toEqual(boxes)
    expect(typeField(cut, boxes, 'start', 25, FOUR_MINUTES).boxes).toEqual(boxes)
    expect(typeField(opened, openedBoxes, 'end', 235.5, FOUR_MINUTES).boxes).toEqual(openedBoxes)
  })

  it("puts the box at the track's edge, not past it, for a value near either end", () => {
    const cut = { ...opened, start: 30, end: 90 }
    const boxes = { start: 25, end: 85 }
    expect(typeField(cut, boxes, 'start', 2, FOUR_MINUTES).boxes).toEqual({ start: 0, end: 85 })
    expect(typeField(cut, boxes, 'end', 238, FOUR_MINUTES).boxes).toEqual({ start: 25, end: 230 })
  })

  it('leaves both boxes for a typed fade length', () => {
    const cut = { ...opened, start: 30, end: 90 }
    const boxes = { start: 100, end: 150 }
    expect(typeField(cut, boxes, 'fadeIn', 20, FOUR_MINUTES)).toEqual({ cut: { ...cut, fadeIn: 20 }, boxes })
    expect(typeField(cut, boxes, 'fadeOut', 5, FOUR_MINUTES)).toEqual({ cut: { ...cut, fadeOut: 5 }, boxes })
  })
})
