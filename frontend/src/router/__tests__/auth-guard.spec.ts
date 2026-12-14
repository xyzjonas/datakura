import { beforeEach, describe, expect, it, vi } from 'vitest'

const whoami = vi.fn()

vi.mock('@/composables/use-auth', () => ({
  useAuth: () => ({ whoami, loginVerified: { value: false } }),
}))
vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ screen: { lt: { md: false } } }),
}))

// importing the router pulls in every view - slow on a cold cache
vi.setConfig({ testTimeout: 60_000 })

describe('router auth guard', () => {
  beforeEach(() => {
    whoami.mockReset()
    vi.restoreAllMocks()
  })

  it.each([
    ['no session', () => whoami.mockResolvedValue(undefined), 'warn'],
    ['whoami throws', () => whoami.mockRejectedValue(new Error('boom')), 'error'],
  ] as const)('redirects to login and logs when %s', async (_label, arrange, logLevel) => {
    arrange()
    const log = vi.spyOn(console, logLevel).mockImplementation(() => {})
    const { default: router } = await import('@/router')

    await router.push('/settings')

    expect(router.currentRoute.value.name).toBe('login')
    expect(log).toHaveBeenCalled()
  })

  it('lets an authenticated user through', async () => {
    whoami.mockResolvedValue({ username: 'alice' })
    const { default: router } = await import('@/router')

    await router.push('/settings')

    expect(router.currentRoute.value.name).toBe('settings')
  })
})
