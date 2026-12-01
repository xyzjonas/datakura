import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent } from 'vue'
import { useCodeFinder } from '../use-code-finder'

const { findCode, push } = vi.hoisted(() => ({ findCode: vi.fn(), push: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesWarehouseFindCode: findCode }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('../use-api', () => ({
  useApi: () => ({
    onResponse: (res: { ok: boolean; data?: unknown }) => (res.ok ? res.data : undefined),
  }),
}))

const run = async (code: string) => {
  let api!: ReturnType<typeof useCodeFinder>
  mount(
    defineComponent({
      setup() {
        api = useCodeFinder()
        return () => null
      },
    }),
  )
  const outcome = await api.find(code)
  await flushPromises()
  return { outcome, api }
}

const reply = (matches: unknown[]) =>
  findCode.mockResolvedValue({ ok: true, data: { data: { code: 'X', matches } } })

beforeEach(() => vi.clearAllMocks())

describe('useCodeFinder', () => {
  it('opens the page of a single match right away', async () => {
    reply([{ entity_type: 'warehouse_item', identifier: '7', code: 'PKG-1' }])

    const { outcome } = await run('PKG-1')

    expect(findCode).toHaveBeenCalledWith({ query: { code: 'PKG-1' } })
    expect(outcome).toBe('navigated')
    expect(push).toHaveBeenCalledWith({ name: 'warehouseItemDetail', params: { itemId: '7' } })
  })

  it('reports an unknown code', async () => {
    reply([])
    const { outcome } = await run('NOPE')
    expect(outcome).toBe('not-found')
    expect(push).not.toHaveBeenCalled()
  })

  it('keeps several matches for the user to choose from', async () => {
    reply([
      { entity_type: 'inbound_order', identifier: 'A', code: 'A' },
      { entity_type: 'outbound_order', identifier: 'A', code: 'A' },
    ])

    const { outcome, api } = await run('A')

    expect(outcome).toBe('ambiguous')
    expect(api.matches.value).toHaveLength(2)
    expect(push).not.toHaveBeenCalled()
  })

  it('says what a page-less entity (location) is instead of navigating', async () => {
    reply([{ entity_type: 'location', identifier: null, code: 'L-1' }])

    const { outcome, api } = await run('L-1')

    expect(outcome).toBe('ambiguous')
    expect(api.matches.value[0]?.entity_type).toBe('location')
    expect(push).not.toHaveBeenCalled()
  })

  it.each([
    ['an error response', () => findCode.mockResolvedValue({ ok: false })],
    ['a network failure', () => findCode.mockRejectedValue(new Error('offline'))],
  ])('fails gracefully on %s', async (_name, arrange) => {
    arrange()
    const { outcome, api } = await run('X')
    expect(outcome).toBe('failed')
    expect(api.loading.value).toBe(false)
    expect(push).not.toHaveBeenCalled()
  })
})
