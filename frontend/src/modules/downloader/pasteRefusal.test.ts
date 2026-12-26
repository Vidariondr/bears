import { describe, expect, it } from 'vitest'
import { ApiError } from '../../shared/api'
import { onItsWayRequest } from './pasteRefusal'

describe('onItsWayRequest', () => {
  it('reads the request a refused video is on its way as', () => {
    const err = new ApiError(409, '{"detail":"That video is already on its way.","request_id":7}', 'on_its_way')
    expect(onItsWayRequest(err)).toBe(7)
  })

  it('is null for a video not admitted yet', () => {
    const err = new ApiError(409, '{"detail":"That video is already on its way.","request_id":null}', 'on_its_way')
    expect(onItsWayRequest(err)).toBeNull()
  })

  it('is null for any other refusal', () => {
    expect(onItsWayRequest(new ApiError(422, '{"detail":"That isn’t a link."}'))).toBeNull()
    expect(onItsWayRequest(new Error('offline'))).toBeNull()
  })
})
