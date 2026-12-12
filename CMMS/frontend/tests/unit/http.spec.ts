import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  clearAccessToken,
  getAccessToken,
  http,
  refreshClient,
  setAccessToken,
} from '@/api/http'

const httpMock = new MockAdapter(http)
const refreshMock = new MockAdapter(refreshClient)

describe('cliente HTTP', () => {
  beforeEach(() => {
    httpMock.reset()
    refreshMock.reset()
    clearAccessToken()
  })

  afterEach(() => {
    clearAccessToken()
  })

  it('renova o token uma vez e repete a requisição original', async () => {
    setAccessToken('token-antigo')
    refreshMock.onPost('/auth/jwt/refresh/').reply(200, { access: 'token-novo' })
    httpMock
      .onGet('/orders/')
      .replyOnce(401, { detail: 'expirado' })
      .onGet('/orders/')
      .reply((config) => [
        200,
        { authorization: config.headers?.Authorization, ok: true },
      ])

    const response = await http.get('/orders/')

    expect(response.status).toBe(200)
    expect(response.data.authorization).toBe('Bearer token-novo')
    expect(getAccessToken()).toBe('token-novo')
    expect(refreshMock.history.post).toHaveLength(1)
  })

  it('não tenta renovar duas vezes quando a repetição também falha', async () => {
    setAccessToken('token-antigo')
    refreshMock.onPost('/auth/jwt/refresh/').reply(200, { access: 'token-novo' })
    httpMock.onGet('/orders/').reply(401, { detail: 'expirado' })

    await expect(http.get('/orders/')).rejects.toBeTruthy()
    expect(refreshMock.history.post).toHaveLength(1)
  })

  it('limpa a sessão e emite evento quando a renovação falha', async () => {
    setAccessToken('token-antigo')
    refreshMock.onPost('/auth/jwt/refresh/').reply(401, { detail: 'inválido' })
    httpMock.onGet('/orders/').reply(401, { detail: 'expirado' })
    const listener = vi.fn()
    window.addEventListener('cmms:session-expired', listener)

    await expect(http.get('/orders/')).rejects.toBeTruthy()

    expect(getAccessToken()).toBeNull()
    expect(listener).toHaveBeenCalledTimes(1)
    window.removeEventListener('cmms:session-expired', listener)
  })

  it('não tenta renovar chamadas de autenticação', async () => {
    httpMock.onPost('/auth/jwt/refresh/').reply(401, { detail: 'inválido' })

    await expect(http.post('/auth/jwt/refresh/', {})).rejects.toBeTruthy()

    expect(httpMock.history.post).toHaveLength(1)
    expect(refreshMock.history.post).toHaveLength(0)
  })
})
