import { describe, expect, it } from 'vitest'
import { formatTime, timeAt } from './time'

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
