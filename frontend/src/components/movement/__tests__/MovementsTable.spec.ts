import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive, ref } from 'vue'
import MovementsTable from '../MovementsTable.vue'

const isAdmin = ref(true)

const mocks = vi.hoisted(() => ({
  getMovements: vi.fn(),
  getUsers: vi.fn(),
  push: vi.fn(),
  route: { query: {} as Record<string, string> },
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesAnalyticsGetWarehouseMovements: mocks.getMovements,
  warehouseApiRoutesUsersGetUsers: mocks.getUsers,
}))
vi.mock('@/composables/use-auth', () => ({
  useAuth: () => ({ isAdmin }),
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown; response: Response }) =>
      response.response.ok ? response.data : undefined,
  }),
}))
vi.mock('vue-router', () => ({
  useRoute: () => mocks.route,
  useRouter: () => ({ push: mocks.push }),
}))

installQuasarPlugin()

const movement = (over: Record<string, unknown> = {}) => ({
  id: 1,
  moved_at: '2026-01-05T10:30:00Z',
  location_from_code: 'A-01',
  location_to_code: 'B-02',
  inbound_order_code: null,
  outbound_order_code: null,
  stock_product: { code: 'P-1', name: 'Hammer', unit_of_measure: 'ks' },
  amount: '3.0000',
  item: null,
  batch_id: null,
  batch_barcode: null,
  worker_username: 'alice',
  ...over,
})

const reply = (rows: unknown[], count = rows.length) => ({
  data: { success: true, data: rows, count },
  response: new Response(null, { status: 200 }),
})

const stubs = {
  RouterLink: { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' },
  StockProductSearchSelect: true,
  WarehouseLocationSearchSelect: true,
  DateRangeFilter: true,
}

const mountTable = async () => {
  const wrapper = mount(MovementsTable, { global: { stubs } })
  await flushPromises()
  return wrapper
}

describe('MovementsTable', () => {
  beforeEach(() => {
    mocks.getMovements.mockReset()
    mocks.push.mockReset()
    isAdmin.value = true
    mocks.getUsers.mockReset().mockResolvedValue({
      data: { data: [{ id: 7, username: 'alice' }] },
      response: new Response(null, { status: 200 }),
    })
    mocks.route.query = reactive({})
  })

  it('renders rows with from -> to, amount with UoM and worker', async () => {
    mocks.getMovements.mockResolvedValue(reply([movement()]))
    const wrapper = await mountTable()

    const text = wrapper.find('tbody').text()
    expect(text).toContain('Hammer')
    expect(text).toContain('A-01')
    expect(text).toContain('B-02')
    expect(text).toContain('3 ks')
    expect(text).toContain('alice')
  })

  it('renders missing relations as dashes and links the order code', async () => {
    mocks.getMovements.mockResolvedValue(
      reply([
        movement({
          id: 1,
          location_from_code: null,
          worker_username: null,
          outbound_order_code: 'VYD-9',
        }),
      ]),
    )
    const wrapper = await mountTable()

    const cells = wrapper.findAll('tbody td').map((td) => td.text())
    expect(cells).toContain('-')
    const link = wrapper.findAll('a').find((a) => a.text() === 'VYD-9')!
    expect(JSON.parse(link.attributes('data-to')!)).toEqual({
      name: 'warehouseOutboundOrderDetail',
      params: { code: 'VYD-9' },
    })
  })

  it('shows the empty state', async () => {
    mocks.getMovements.mockResolvedValue(reply([]))
    const wrapper = await mountTable()

    expect(wrapper.text()).toContain('Žádné pohyby nenalezeny')
  })

  it('survives a failed request', async () => {
    mocks.getMovements.mockResolvedValue({ response: new Response(null, { status: 500 }) })
    const wrapper = await mountTable()

    expect(wrapper.text()).toContain('Žádné pohyby nenalezeny')
  })

  it('sends page, page size and URL filters to the API', async () => {
    mocks.route.query = reactive({ page: '2', page_size: '50', order: 'PRJ', product: 'P-1' })
    mocks.getMovements.mockResolvedValue(reply([movement()], 120))
    await mountTable()

    expect(mocks.getMovements).toHaveBeenCalledWith({
      query: expect.objectContaining({
        page: 2,
        page_size: 50,
        order_code: 'PRJ',
        stock_product_code: 'P-1',
      }),
    })
  })

  it('refetches when a filter in the URL changes', async () => {
    mocks.getMovements.mockResolvedValue(reply([movement()]))
    await mountTable()
    expect(mocks.getMovements).toHaveBeenCalledTimes(1)

    mocks.route.query.search = 'saw'
    await flushPromises()

    expect(mocks.getMovements).toHaveBeenCalledTimes(2)
    expect(mocks.getMovements.mock.calls[1][0].query.search).toBe('saw')
  })

  it('typing into the order filter pushes it to the URL query', async () => {
    mocks.getMovements.mockResolvedValue(reply([movement()]))
    const wrapper = await mountTable()

    await wrapper.find('input[data-test="movement-order"]').setValue('PRJ-1')
    await new Promise((resolve) => setTimeout(resolve, 400))

    expect(mocks.push.mock.calls.at(-1)![0].query).toMatchObject({ order: 'PRJ-1' })
  })

  it.each([
    [true, 1, 1],
    [false, 0, 0],
  ])(
    'admin=%s: worker select count=%i, users requests=%i',
    async (admin, selects, userCalls) => {
      isAdmin.value = admin
      mocks.getMovements.mockResolvedValue(reply([movement()]))
      const wrapper = await mountTable()

      expect(wrapper.findAll('[data-test="movement-worker"]')).toHaveLength(selects)
      expect(mocks.getUsers).toHaveBeenCalledTimes(userCalls)
    },
  )
})
