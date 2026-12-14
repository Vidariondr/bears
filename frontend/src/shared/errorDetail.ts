/** A readable message for a failed request: FastAPI's `{"detail": "..."}` when the body is that
 * (and the detail is a string), otherwise the raw message. */
export function errorDetail(err: unknown): string {
  if (!(err instanceof Error)) return String(err)
  try {
    const parsed = JSON.parse(err.message)
    if (typeof parsed?.detail === 'string') return parsed.detail
  } catch {
    // not JSON
  }
  return err.message
}
