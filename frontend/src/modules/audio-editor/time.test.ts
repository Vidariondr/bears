import { describe, expect, it } from 'vitest'
import { formatFade, formatTime, parseFade, parseTime, timeAt } from './time'

describe('fade lengths', () => {
  it('show as seconds to a tenth', () => {
    expect(formatFade(3)).toBe('3.0 s')
    expect(formatFade(0.25)).toBe('0.3 s')
    expect(formatFade(0)).toBe('0.0 s')
  })

  it('are typed as seconds, with or without the unit', () => {
    expect(parseFade('2.5')).toBe(2.5)
    expect(parseFade('3.0 s')).toBe(3)
    expect(parseFade(' 4s ')).toBe(4)
    expect(parseFade('0:02')).toBe(2)
    expect(parseFade('loud')).toBeNull()
  })
})

describe('parseTime', () => {
  it('reads m:ss.cc, m:ss and plain seconds', () => {
    expect(parseTime('1:02.45')).toBeCloseTo(62.45, 6)
    expect(parseTime('0:07')).toBe(7)
    expect(parseTime('2.5')).toBe(2.5)
    expect(parseTime(' 62:05.10 ')).toBeCloseTo(3725.1, 6)
  })

  it('reads what formatTime writes', () => {
    expect(parseTime(formatTime(187.5))).toBe(187.5)
  })

  it('refuses anything else', () => {
    expect(parseTime('')).toBeNull()
    expect(parseTime('abc')).toBeNull()
    expect(parseTime('1:75')).toBeNull()
    expect(parseTime('-3')).toBeNull()
    expect(parseTime('1:2:3')).toBeNull()
  })
})

describe('formatTime', () => {
  it('shows minutes, seconds and hundredths', () => {
    expect(formatTime(0)).toBe('0:00.00')
    expect(formatTime(2.45)).toBe('0:02.45')
    expect(formatTime(187.5)).toBe('3:07.50')
  })

  it('counts minutes past an hour', () => {
    expect(formatTime(3725.1)).toBe('62:05.10')
  })

  it('never rounds up to 60 seconds', () => {
    expect(formatTime(59.999)).toBe('0:59.99')
  })
})

describe('timeAt', () => {
  it('maps a point across the waveform to track time', () => {
    expect(timeAt(0, 400, 0, 200)).toBe(0)
    expect(timeAt(100, 400, 0, 200)).toBe(50)
    expect(timeAt(200, 400, 10, 20)).toBe(15)
  })

  it('stays within what the waveform shows', () => {
    expect(timeAt(-5, 400, 10, 20)).toBe(10)
    expect(timeAt(450, 400, 10, 20)).toBe(20)
  })
})
