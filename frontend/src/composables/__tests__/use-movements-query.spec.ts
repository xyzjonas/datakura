import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { emptyMovementFilters, useMovementsQuery } from '../query/use-movements-query'

const mocks = vi.hoisted(() => ({ push: vi.fn(), route: { query: {} as Record<string, string> } }))

vi.mock('vue-router', () => ({
  useRoute: () => mocks.route,
  useRouter: () => ({ push: mocks.push }),
}))

const setQuery = (query: Record<string, string>) => {
  mocks.route.query = reactive(query)
}

const pushedQuery = () => mocks.push.mock.calls.at(-1)![0].query

describe('useMovementsQuery', () => {
  beforeEach(() => {
    mocks.push.mockReset()
    setQuery({})
  })

  it('has defaults without any query', () => {
    const q = useMovementsQuery()

    expect([q.page.value, q.pageSize.value]).toEqual([1, 20])
    expect(q.filters.value).toEqual(emptyMovementFilters())
    expect(q.hasFilters.value).toBe(false)
    expect(Object.values(q.filterParams.value).every((v) => v === undefined)).toBe(true)
  })

  it('reads page and every filter from the URL', () => {
    setQuery({
      page: '3',
      page_size: '50',
      from: '2026-01-01',
      to: '2026-01-31',
      product: 'P-1',
      location_from: 'A-01',
      location_to: 'B-02',
      batch: 'LOT',
      worker: '7',
      order: 'PRJ-1',
      search: 'saw',
    })
    const q = useMovementsQuery()

    expect([q.page.value, q.pageSize.value]).toEqual([3, 50])
    expect(q.filters.value).toEqual({
      range: { from: '2026-01-01', to: '2026-01-31' },
      product: 'P-1',
      locationFrom: 'A-01',
      locationTo: 'B-02',
      batch: 'LOT',
      workerId: 7,
      orderCode: 'PRJ-1',
      search: 'saw',
    })
    expect(q.hasFilters.value).toBe(true)
  })

  it.each([['abc'], ['-2'], ['0'], ['1.5']])('ignores invalid numeric value %s', (raw) => {
    setQuery({ page: raw, page_size: raw, worker: raw })
    const q = useMovementsQuery()

    expect([q.page.value, q.pageSize.value, q.filters.value.workerId]).toEqual([1, 20, null])
  })

  it('maps filters to API params with inclusive day bounds', () => {
    setQuery({ from: '2026-01-01', to: '2026-01-31', product: 'P-1', order: 'X', worker: '2' })
    const params = useMovementsQuery().filterParams.value

    expect(new Date(params.from_date!).getTime()).toBe(new Date('2026-01-01T00:00:00').getTime())
    expect(new Date(params.to_date!).getTime()).toBe(new Date('2026-01-31T23:59:59.999').getTime())
    expect(params).toMatchObject({ stock_product_code: 'P-1', order_code: 'X', worker_id: 2 })
  })

  it('leaves the range open ended on one side', () => {
    setQuery({ from: '2026-01-01' })
    const params = useMovementsQuery().filterParams.value

    expect(params.from_date).toBeDefined()
    expect(params.to_date).toBeUndefined()
  })

  it('writes filters to the URL and resets the page', () => {
    setQuery({ page: '4', search: 'old' })
    const q = useMovementsQuery()

    q.filters.value = { ...q.filters.value, search: 'new', workerId: 3, locationTo: 'C-1' }

    expect(pushedQuery()).toEqual({ search: 'new', worker: '3', location_to: 'C-1' })
  })

  it('reset drops all filters but keeps the page size', () => {
    setQuery({ page: '2', page_size: '50', product: 'P-1', batch: 'LOT' })
    const q = useMovementsQuery()

    q.reset()

    expect(pushedQuery()).toEqual({ page_size: '50' })
  })

  it('writes page and page size', () => {
    const q = useMovementsQuery()

    q.page.value = 2
    expect(pushedQuery()).toEqual({ page: '2' })
    q.pageSize.value = 50
    expect(pushedQuery()).toEqual({ page_size: '50' })
  })
})
