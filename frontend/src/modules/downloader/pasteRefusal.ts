import { ApiError } from '../../shared/api'

/** The Downloader request a refused pasted video is already on its way as (the 409 with
 * `X-Error-Code: on_its_way` carries its `request_id`); null for any other error, or when it
 * hasn't been admitted yet. */
export function onItsWayRequest(err: unknown): number | null {
  if (!(err instanceof ApiError) || err.code !== 'on_its_way') return null
  try {
    const id = JSON.parse(err.message)?.request_id
    return typeof id === 'number' ? id : null
  } catch {
    return null
  }
}
