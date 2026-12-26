import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createToasts, TOAST_MS } from './toasts'

describe('the toast', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('shows the text it was given', () => {
    const toasts = createToasts()
    toasts.show('No preview found for “Yeah!”')
    expect(toasts.current()?.text).toBe('No preview found for “Yeah!”')
  })

  it('goes by itself after about 4 seconds', () => {
    const toasts = createToasts()
    toasts.show('Hello')
    vi.advanceTimersByTime(3900)
    expect(toasts.current()?.text).toBe('Hello')
    vi.advanceTimersByTime(200)
    expect(toasts.current()).toBeNull()
    expect(TOAST_MS).toBe(4000)
  })

  it('goes when dismissed', () => {
    const toasts = createToasts()
    toasts.show('Hello')
    toasts.dismiss()
    expect(toasts.current()).toBeNull()
  })

  it('is replaced by a new one, which gets its own full time', () => {
    const toasts = createToasts()
    toasts.show('First')
    const first = toasts.current()
    vi.advanceTimersByTime(3000)
    toasts.show('Second')
    expect(toasts.current()?.text).toBe('Second')
    expect(toasts.current()?.id).not.toBe(first?.id)
    vi.advanceTimersByTime(3000)
    expect(toasts.current()?.text).toBe('Second')
    vi.advanceTimersByTime(1000)
    expect(toasts.current()).toBeNull()
  })

  it('tells its listeners when it changes', () => {
    const toasts = createToasts()
    const listener = vi.fn()
    const unsubscribe = toasts.subscribe(listener)
    toasts.show('Hello')
    vi.advanceTimersByTime(TOAST_MS)
    expect(listener).toHaveBeenCalledTimes(2)
    unsubscribe()
    toasts.show('Again')
    expect(listener).toHaveBeenCalledTimes(2)
  })
})
