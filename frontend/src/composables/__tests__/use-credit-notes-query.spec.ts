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
    expect(q.year.value).toBeNull()
    expect(q.yearOf.value).toBe('confirmed')
    expect(q.confirmedFrom.value).toBeNull()
    expect(q.confirmedTo.value).toBeNull()
  })

  it('reads everything from the URL', () => {
    setQuery({
      page: '3',
      page_size: '50',
      search: 'abc',
      state: 'rejected',
      year: '2025',
      year_of: 'created',
      confirmed_from: '2026-01-01',
      confirmed_to: '2026-02-01',
    })
    const q = useCreditNotesQuery()

    expect([q.page.value, q.pageSize.value, q.search.value]).toEqual([3, 50, 'abc'])
    expect([q.state.value, q.year.value, q.yearOf.value]).toEqual(['rejected', 2025, 'created'])
    expect([q.confirmedFrom.value, q.confirmedTo.value]).toEqual(['2026-01-01', '2026-02-01'])
  })

  it.each([
    ['state', 'draft'],
    ['year', 'abc'],
    ['page', 'abc'],
  ])('falls back to the default for an invalid %s (%s)', (name, raw) => {
    setQuery({ [name]: raw })
    const q = useCreditNotesQuery()

    expect(name === 'state' ? q.state.value : name === 'year' ? q.year.value : q.page.value).toBe(
      name === 'page' ? 1 : null,
    )
  })

  it('unknown year_of means confirmed', () => {
    setQuery({ year_of: 'paid' })

    expect(useCreditNotesQuery().yearOf.value).toBe('confirmed')
  })

  it('a changed filter goes to the URL and starts from the first page', () => {
    setQuery({ page: '4', search: 'x' })
    const q = useCreditNotesQuery()

    q.state.value = 'confirmed'

    expect(pushedQuery()).toEqual({ search: 'x', state: 'confirmed' })
  })

  it('clearing a filter removes it from the URL', () => {
    setQuery({ state: 'confirmed', year: '2025' })
    const q = useCreditNotesQuery()

    q.state.value = null
    expect(pushedQuery()).toEqual({ year: '2025' })

    q.year.value = null
    expect(pushedQuery()).toEqual({ state: 'confirmed' })
  })

  it('changing the page keeps the page and the other filters', () => {
    setQuery({ state: 'confirmed' })
    const q = useCreditNotesQuery()

    q.page.value = 2

    expect(pushedQuery()).toEqual({ state: 'confirmed', page: '2' })
  })
})
