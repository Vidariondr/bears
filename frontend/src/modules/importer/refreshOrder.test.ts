import { describe, expect, it } from 'vitest'
import { refreshOrder } from './refreshOrder'

describe('refreshOrder', () => {
  it('applies replies that land in the order they were asked', () => {
    const order = refreshOrder()
    const first = order.ask()
    const second = order.ask()

    expect(order.lands(first)).toBe(true)
    expect(order.lands(second)).toBe(true)
  })

  it('drops a reply asked before a newer one that already landed', () => {
    const order = refreshOrder()
    const poll = order.ask()
    const afterAccept = order.ask()

    expect(order.lands(afterAccept)).toBe(true)
    expect(order.lands(poll)).toBe(false)
  })

  it('drops a reply asked before a local write', () => {
    const order = refreshOrder()
    const poll = order.ask()
    order.wrote()

    expect(order.lands(poll)).toBe(false)
  })

  it('applies a reply asked after a local write', () => {
    const order = refreshOrder()
    order.wrote()
    const afterWrite = order.ask()

    expect(order.lands(afterWrite)).toBe(true)
  })

  it('drops a reply asked before a write through a setter it wraps, which still sets', () => {
    const order = refreshOrder()
    const set: string[] = []
    const setList = order.writes((value: string) => set.push(value))
    const poll = order.ask()
    setList('accepted locally')

    expect(set).toEqual(['accepted locally'])
    expect(order.lands(poll)).toBe(false)
  })

  it('never starves: a reply still lands while newer ones are only asked, not landed', () => {
    const order = refreshOrder()
    const slow = order.ask()
    order.ask()
    order.ask()

    expect(order.lands(slow)).toBe(true)
  })
})
