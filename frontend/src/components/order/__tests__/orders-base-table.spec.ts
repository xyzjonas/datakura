import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import OrdersBaseTable from '../OrdersBaseTable.vue'

vi.mock('@/composables/query/use-products-query', async () => {
  const { ref } = await import('vue')
  return {
    useQueryProducts: () => ({
      page: ref(1),
      pageSize: ref(20),
      search: ref(''),
      stockProductCode: ref<string | null>(null),
      includeAll: ref(false),
    }),
  }
})

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  const { ref } = await import('vue')
  return {
    ...actual,
    useRoute: () => ({ query: {} }),
    useRouter: () => ({ push: vi.fn(), currentRoute: ref({}) }),
  }
})

installQuasarPlugin()

const baseOrder = {
  code: 'IN-1',
  state: 'new',
  created: '2026-01-01T12:00:00Z',
  supplier: { name: 'Supplier X' },
  items: [{ amount: 2, unit_price: 10 }],
  currency: 'CZK',
  warehouse_orders: [],
  duplicate_external_codes: [],
}

const mountTable = async (order: Record<string, unknown>, orderType?: 'inbound' | 'outbound') => {
  const wrapper = mount(OrdersBaseTable, {
    props: {
      fetchOrders: async () => [{ ...baseOrder, ...order }] as never,
      orderType,
    },
    global: {
      stubs: {
        SearchInput: true,
        StockProductSearchSelect: true,
        IncludeAllToggle: true,
        CustomerLink: true,
        RouterLink: true,
        InboundOrderStateBadge: true,
        DuplicateCodeBadge: true,
      },
    },
  })
  await flushPromises()
  return wrapper
}

const headers = (w: Awaited<ReturnType<typeof mountTable>>) =>
  w.findAll('thead th').map((th) => th.text().replace('arrow_upward', ''))

describe('OrdersBaseTable (issued orders)', () => {
  it('orders columns as requested, extras appended', async () => {
    const w = await mountTable({})
    expect(headers(w)).toEqual([
      'Kód',
      'Dodavatel',
      'Číslo faktury dodavatele',
      'Datum dodání',
      'Stav',
      'Počet položek',
      'Příjemka',
      'Datum vytvoření',
      'Popis',
      'Číslo objednávky zákazníka',
      'Celková částka',
    ])
  })

  it.each([
    [{ invoice: { external_code: 'FV-77' } }, 'FV-77'],
    [{ invoice: null }, ''],
    [{}, ''],
  ])('renders supplier invoice number for %j', async (order, expected) => {
    const w = await mountTable(order)
    const cells = w.findAll('tbody tr td')
    expect(cells[2]!.text()).toBe(expected)
  })

  it.each([
    [{ requested_delivery_date: '2026-03-05' }, '5. 3. 2026'],
    [{ requested_delivery_date: null }, '-'],
  ])('renders delivery date for %j', async (order, expected) => {
    const w = await mountTable(order)
    const cells = w.findAll('tbody tr td')
    expect(cells[3]!.text()).toBe(expected)
  })

  it('omits invoice/delivery columns for outbound', async () => {
    const w = await mountTable({}, 'outbound')
    expect(headers(w)).not.toContain('Datum dodání')
  })
})
