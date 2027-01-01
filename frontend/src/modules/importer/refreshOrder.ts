/**
 * Which of a page's refresh replies may still write its state. A reply is dropped when a newer
 * reply already landed or the page wrote the same state itself since the reply was asked for:
 * otherwise a poll in flight across an Accept puts the handled track back, and Recently handled
 * goes stale until the next poll (#42). A reply is never dropped just because newer ones are
 * still on their way, so a slow server can't keep every poll from landing.
 */
export function refreshOrder() {
  let asked = 0
  let current = 0
  /** The page changed the same state itself: replies asked before now are out of date. */
  function wrote(): void {
    current = ++asked
  }
  return {
    /** A refresh starts; pass the ticket to `lands` when its reply arrives. */
    ask(): number {
      return ++asked
    },
    /** Whether the reply asked with `ticket` may write the page's state (then it's the newest). */
    lands(ticket: number): boolean {
      if (ticket <= current) return false
      current = ticket
      return true
    },
    wrote,
    /** `set` for the page's own writes of the refreshed state: each call is a `wrote`. */
    writes<A extends unknown[]>(set: (...args: A) => void): (...args: A) => void {
      return (...args) => {
        wrote()
        set(...args)
      }
    },
  }
}
