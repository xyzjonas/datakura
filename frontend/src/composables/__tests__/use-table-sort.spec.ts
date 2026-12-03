import { describe, expect, it } from 'vitest'
import { createApp, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { parseOrdering, toOrdering, useTableSort, type SortFieldMap } from '../use-table-sort'

const fieldMap: SortFieldMap = { code: 'code', partner: 'customer', created: 'created' }

describe('parseOrdering', () => {
  it.each([
    [undefined, null, false],
    ['', null, false],
    ['code', 'code', false],
    ['-created', 'created', true],
    ['customer', 'partner', false],
    ['-customer,code', 'partner', true],
    [' -code ', 'code', true],
    ['unknown', null, false],
    ['-', null, false],
  ])('%s -> sortBy %s, descending %s', (raw, sortBy, descending) => {
    expect(parseOrdering(raw, fieldMap)).toEqual({ sortBy, descending })
  })
})

describe('toOrdering', () => {
  it.each([
    ['code', false, 'code'],
    ['code', true, '-code'],
    ['partner', true, '-customer'],
    ['unmapped', false, undefined],
    [null, false, undefined],
    [undefined, true, undefined],
  ])('%s/%s -> %s', (sortBy, descending, expected) => {
    expect(toOrdering(sortBy, descending, fieldMap)).toBe(expected)
  })
})

async function setup(initialUrl = '/') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div />' } }],
  })
  router.push(initialUrl)
  await router.isReady()
  const pagination = ref({ page: 3, rowsPerPage: 20, rowsNumber: 100 } as Record<string, unknown>)
  let sort!: ReturnType<typeof useTableSort>
  const app = createApp({
    setup() {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      sort = useTableSort(fieldMap, pagination as any)
      return () => null
    },
  })
  app.use(router)
  app.mount(document.createElement('div'))
  return { router, pagination, sort }
}

describe('useTableSort', () => {
  it('reads the initial sort from the URL into the pagination model', async () => {
    const { pagination, sort } = await setup('/?ordering=-customer&page=2')
    expect(sort.ordering.value).toBe('-customer')
    expect(pagination.value).toMatchObject({ sortBy: 'partner', descending: true })
  })

  it('writes a changed sort to the URL and resets the page', async () => {
    const { router, pagination, sort } = await setup('/?page=3&search=abc')
    const changed = sort.onRequest({ sortBy: 'code', descending: true, page: 3 })
    await router.isReady()
    await new Promise((r) => setTimeout(r))
    expect(changed).toBe(true)
    expect(router.currentRoute.value.query).toEqual({ search: 'abc', ordering: '-code' })
    expect(pagination.value).toMatchObject({ page: 1, sortBy: 'code', descending: true })
  })

  it('ignores a request without sort change (e.g. paging)', async () => {
    const { router, sort } = await setup('/?ordering=code&page=2')
    expect(sort.onRequest({ sortBy: 'code', descending: false, page: 3 })).toBe(false)
    expect(router.currentRoute.value.query).toEqual({ ordering: 'code', page: '2' })
  })

  it('clears the ordering when the sort is removed', async () => {
    const { router, sort } = await setup('/?ordering=code')
    expect(sort.onRequest({ sortBy: null, descending: false, page: 1 })).toBe(true)
    await new Promise((r) => setTimeout(r))
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('marks only mapped columns sortable', async () => {
    const { sort } = await setup()
    expect(sort.withSortable([{ name: 'code' }, { name: 'itemsCount' }])).toEqual([
      { name: 'code', sortable: true },
      { name: 'itemsCount' },
    ])
  })
})
