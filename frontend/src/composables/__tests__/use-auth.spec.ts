import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  whoami: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesAuthWhoami: mocks.whoami,
  warehouseApiRoutesAuthLoginUser: mocks.login,
  warehouseApiRoutesAuthLogoutUser: mocks.logout,
}))
vi.mock('@/utils/api-client', () => ({ configureApiClient: vi.fn() }))
vi.mock('@/utils/api-base-url', () => ({ isNativePlatform: () => false }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../use-api', () => ({
  // mirrors the real `onResponse`: returns `data` for ok responses, undefined otherwise
  useApi: () => ({
    onResponse: (r: { response: { ok: boolean }; data: unknown }) =>
      r.response.ok ? r.data : undefined,
  }),
}))

import { useAuth } from '../use-auth'

const authData = { username: 'jonas', expiry_date: '2030-01-01T00:00:00Z' }

const response = (ok: boolean, data: unknown, status = ok ? 200 : 401) => ({
  data,
  response: {
    ok,
    status,
    url: 'https://x/api/v1/auth/whoami',
    headers: new Headers(),
    text: async () => '',
  },
})

describe('useAuth', () => {
  beforeEach(() => {
    mocks.whoami.mockReset()
    mocks.login.mockReset()
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  it('whoami requests JSON explicitly (no Content-Type sniffing)', async () => {
    mocks.whoami.mockResolvedValue(response(true, { data: authData }))
    await useAuth().whoami()
    expect(mocks.whoami).toHaveBeenCalledWith(expect.objectContaining({ parseAs: 'json' }))
  })

  it('whoami returns the user and verifies the login on a valid body', async () => {
    mocks.whoami.mockResolvedValue(response(true, { data: authData }))
    const auth = useAuth()
    expect(await auth.whoami()).toEqual(authData)
    expect(auth.loginVerified.value).toBe(true)
    expect(auth.expiryDate.value).toEqual(new Date(authData.expiry_date))
  })

  it('whoami returns undefined on 401', async () => {
    mocks.whoami.mockResolvedValue(response(false, undefined))
    const auth = useAuth()
    expect(await auth.whoami()).toBeUndefined()
    expect(auth.loginVerified.value).toBe(false)
  })

  it.each([
    ['a stream (missing Content-Type)', new ReadableStream()],
    ['a plain string', '<html></html>'],
    ['an empty object', {}],
    ['a body without data', { success: true }],
    ['a body with incomplete data', { data: { username: 'jonas' } }],
  ])('whoami throws and resets on 2xx with %s', async (_name, body) => {
    mocks.whoami.mockResolvedValue(response(true, body))
    const auth = useAuth()
    await expect(auth.whoami()).rejects.toThrow('Unexpected whoami response')
    expect(auth.loginVerified.value).toBe(false)
    expect(console.error).toHaveBeenCalled()
  })

  it('signin succeeds with a valid body', async () => {
    mocks.login.mockResolvedValue(response(true, { data: authData }))
    const auth = useAuth()
    expect(await auth.signin('jonas', 'pw')).toBe(true)
    expect(mocks.login).toHaveBeenCalledWith(expect.objectContaining({ parseAs: 'json' }))
    expect(auth.loginVerified.value).toBe(true)
  })

  it('signin returns false on 401', async () => {
    mocks.login.mockResolvedValue(response(false, undefined, 401))
    const auth = useAuth()
    expect(await auth.signin('jonas', 'bad')).toBe(false)
    expect(auth.loginVerified.value).toBe(false)
  })

  it.each([[new ReadableStream()], [{}], [{ data: { username: 'jonas' } }]])(
    'signin does not log in on a malformed 2xx body',
    async (body) => {
      mocks.login.mockResolvedValue(response(true, body))
      const auth = useAuth()
      expect(await auth.signin('jonas', 'pw')).toBe(false)
      expect(auth.loginVerified.value).toBe(false)
    },
  )
})
