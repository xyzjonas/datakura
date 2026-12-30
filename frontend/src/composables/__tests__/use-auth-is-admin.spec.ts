import { describe, expect, it, vi } from 'vitest'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

import { useAuth } from '../use-auth'

describe('useAuth.isAdmin', () => {
  it.each([
    [{ group: 'superuser', is_superuser: true }, true],
    [{ group: 'admin' }, true],
    [{ is_superuser: true }, true],
    [{ group: 'warehouse' }, false],
    [{ group: null }, false],
    [{}, false],
  ])('%j -> %s', (data, expected) => {
    const { user, isAdmin } = useAuth()
    user.value = data
    expect(isAdmin.value).toBe(expected)
  })
})
