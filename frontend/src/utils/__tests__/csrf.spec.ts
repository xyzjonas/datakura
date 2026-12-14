import { beforeEach, describe, expect, it, vi } from 'vitest'

const native = vi.hoisted(() => ({ value: false }))
vi.mock('@capacitor/core', () => ({ Capacitor: { isNativePlatform: () => native.value } }))
const getCsrf = vi.hoisted(() => vi.fn())
vi.mock('@/client/sdk.gen', () => ({ warehouseApiRoutesAuthGetCsrf: getCsrf }))

import { loadCsrfToken } from '../csrf'

const setMeta = (token: string) => {
  document.head.innerHTML = `<meta name="csrf-token" content="${token}">`
}

describe('loadCsrfToken', () => {
  beforeEach(() => {
    native.value = false
    document.head.innerHTML = ''
    getCsrf.mockReset()
  })

  it('reads the SSR meta tag on the web without calling the server', async () => {
    setMeta('from-meta')
    expect(await loadCsrfToken()).toBe('from-meta')
    expect(getCsrf).not.toHaveBeenCalled()
  })

  it('returns null on the web when the meta tag is missing', async () => {
    expect(await loadCsrfToken()).toBeNull()
  })

  it('fetches the token from the server natively, ignoring the meta tag', async () => {
    native.value = true
    setMeta('from-meta')
    getCsrf.mockResolvedValue({ data: { data: { token: 'from-server' } } })
    expect(await loadCsrfToken()).toBe('from-server')
  })

  it.each([
    ['empty response', () => Promise.resolve({ data: undefined })],
    ['unreachable server', () => Promise.reject(new Error('network'))],
  ])('returns null natively on %s', async (_name, impl) => {
    native.value = true
    getCsrf.mockImplementation(impl)
    expect(await loadCsrfToken()).toBeNull()
  })
})
