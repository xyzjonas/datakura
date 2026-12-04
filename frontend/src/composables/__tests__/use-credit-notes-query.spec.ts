import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { useCreditNotesQuery } from '../query/use-credit-notes-query'

const mocks = vi.hoisted(() => ({ push: vi.fn(), route: { query: {} as Record<string, string> } }))

vi.mock('vue-router', () => ({
  useRoute: () => mocks.route,
  useRouter: () => ({ push: mocks.push }),
}))

const setQuery = (query: Record<string, string>) => {
  mocks.route.query = reactive(query)
}

const pushedQuery = () => mocks.push.mock.calls.at(-1)![0].query

describe('useCreditNotesQuery', () => {
  beforeEach(() => {
    mocks.push.mockReset()
    setQuery({})
  })

  it('has defaults without any query', () => {
    const q = useCreditNotesQuery()

    expect(q.page.value).toBe(1)
    expect(q.pageSize.value).toBe(20)
    expect(q.search.value).toBe('')
    expect(q.state.value).toBeNull()
    expect(q.confirmedFrom.value).toBeNull()
    expect(q.confirmedTo.value).toBeNull()
  })

  it('reads everything from the URL', () => {
    setQuery({
      page: '3',
      page_size: '50',
      search: 'abc',
      state: 'rejected',
      confirmed_from: '2026-01-01',
      confirmed_to: '2026-02-01',
    })
    const q = useCreditNotesQuery()

    expect([q.page.value, q.pageSize.value, q.search.value]).toEqual([3, 50, 'abc'])
    expect([q.state.value]).toEqual(['rejected'])
    expect([q.confirmedFrom.value, q.confirmedTo.value]).toEqual(['2026-01-01', '2026-02-01'])
  })

  it.each([
    ['state', 'draft'],
    ['page', 'abc'],
  ])('falls back to the default for an invalid %s (%s)', (name, raw) => {
    setQuery({ [name]: raw })
    const q = useCreditNotesQuery()

    expect(name === 'state' ? q.state.value : q.page.value).toBe(
      name === 'page' ? 1 : null,
    )
  })

  it('a changed filter goes to the URL and starts from the first page', () => {
    setQuery({ page: '4', search: 'x' })
    const q = useCreditNotesQuery()

    q.state.value = 'confirmed'

    expect(pushedQuery()).toEqual({ search: 'x', state: 'confirmed' })
  })

  it('clearing a filter removes it from the URL', () => {
    setQuery({ state: 'confirmed', search: 'x' })
    const q = useCreditNotesQuery()

    q.state.value = null
    expect(pushedQuery()).toEqual({ search: 'x' })

    q.search.value = ''
    expect(pushedQuery()).toEqual({ state: 'confirmed' })
  })

  it('changing the page keeps the page and the other filters', () => {
    setQuery({ state: 'confirmed' })
    const q = useCreditNotesQuery()

    q.page.value = 2

    expect(pushedQuery()).toEqual({ state: 'confirmed', page: '2' })
  })

  it('the confirmed range is read from and written to the URL in one navigation', () => {
    setQuery({ page: '3', confirmed_from: '2026-01-01', state: 'confirmed' })
    const q = useCreditNotesQuery()

    expect(q.confirmedRange.value).toEqual({ from: '2026-01-01', to: null })

    q.confirmedRange.value = { from: '2026-02-01', to: '2026-02-28' }

    expect(mocks.push).toHaveBeenCalledTimes(1)
    expect(pushedQuery()).toEqual({
      state: 'confirmed',
      confirmed_from: '2026-02-01',
      confirmed_to: '2026-02-28',
    })
  })

  it('clearing the confirmed range removes both bounds', () => {
    setQuery({ confirmed_from: '2026-01-01', confirmed_to: '2026-02-01' })

    useCreditNotesQuery().confirmedRange.value = { from: null, to: null }

    expect(pushedQuery()).toEqual({})
  })
})
