import { describe, expect, it } from 'vitest'
import { columns } from './peaks'

// Server peaks: signed bytes, min, max pairs at 100 per second.
const pairs = (...p: [number, number][]) => Int8Array.from(p.flat())
// The columns back in byte units, so the expectations stay whole numbers.
const bytes = (out: Float32Array) => Array.from(out, (v) => Math.round(v * 127))

describe('columns', () => {
  it('folds the pairs under each column into its lowest min and highest max, scaled to ±1', () => {
    // 0.04 s of audio: four pairs, drawn into two columns.
    const peaks = pairs([-10, 20], [-127, 5], [0, 127], [-30, 30])

    const out = columns(peaks, 0, 0.04, 2)

    expect(bytes(out)).toEqual([-127, 20, -30, 127])
  })

  it('draws only the stretch between from and to', () => {
    const peaks = pairs([-1, 1], [-2, 2], [-3, 3], [-4, 4])

    const out = columns(peaks, 0.02, 0.04, 1)

    expect(bytes(out)).toEqual([-4, 4])
  })

  it('repeats a pair across columns when zoomed in further than 100 per second', () => {
    const peaks = pairs([-127, 127], [0, 0])

    const out = columns(peaks, 0, 0.01, 4)

    expect(bytes(out)).toEqual([-127, 127, -127, 127, -127, 127, -127, 127])
  })

  it('leaves columns past the end of the audio flat', () => {
    const peaks = pairs([-127, 127])

    const out = columns(peaks, 0, 0.02, 2)

    expect(bytes(out)).toEqual([-127, 127, 0, 0])
  })

  it('gives no columns for no width', () => {
    expect(columns(pairs([-1, 1]), 0, 1, 0)).toHaveLength(0)
  })
})
