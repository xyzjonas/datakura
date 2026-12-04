import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import CreditNotesTable from '../CreditNotesTable.vue'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ list: vi.fn(), goToCreditNote: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesCreditNotesGetCreditNotes: mocks.list }))
vi.mock('@/composables/use-app-router', () => ({
  useAppRouter: () => ({
    goToCreditNote: mocks.goToCreditNote,
    goToOrderIn: vi.fn(),
    goToOrderOut: vi.fn(),
  }),
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data: unknown }) => response.data }),
}))
vi.mock('@/composables/query/use-credit-notes-query', () => ({
  useCreditNotesQuery: () => ({
    page: ref(2),
    pageSize: ref(10),
    search: ref('needle'),
    state: ref('confirmed'),
    year: ref(2025),
    yearOf: ref('created'),
    confirmedFrom: ref('2025-01-01'),
    confirmedTo: ref(null),
  }),
}))
vi.mock('@/composables/query/use-products-query', () => ({
  useQueryProducts: () => ({ customerCode: ref('CUS-1') }),
}))
vi.mock('@/composables/use-table-sort', () => ({
  useTableSort: () => ({
    ordering: ref('-code'),
    onRequest: () => false,
    withSortable: (columns: unknown[]) => columns,
  }),
}))

const party = (name: string) => ({ code: name, name })

const note = (code: string) => ({
  code,
  state: 'waiting_for_confirmation',
  reason: `Reason of ${code}`,
  confirmed_date: null,
  created: '2026-01-01T10:00:00Z',
  total_price: 100,
  total_price_with_tax: 121,
  order: {
    code: 'ORD-1',
    currency: 'CZK',
    customer: party('Customer s.r.o.'),
    supplier: party('Supplier a.s.'),
  },
})

const mountTable = async (direction: 'issued' | 'received', codes = ['DV1']) => {
  mocks.list.mockResolvedValue({ data: { data: codes.map(note), count: codes.length } })
  const wrapper = mount(CreditNotesTable, {
    props: { direction },
    global: { stubs: { CreditNoteFilters: true, CustomerLink: true, GenericStateBadge: true } },
  })
  await flushPromises()
  return wrapper
}

describe('CreditNotesTable', () => {
  beforeEach(() => {
    mocks.list.mockReset()
    mocks.goToCreditNote.mockReset()
  })

  it.each(['issued', 'received'] as const)(
    'asks the %s list with every filter, sort and page of the URL',
    async (direction) => {
      await mountTable(direction)

      expect(mocks.list).toHaveBeenCalledWith({
        path: { direction },
        query: {
          page: 2,
          page_size: 10,
          search_term: 'needle',
          ordering: '-code',
          counterparty_code: 'CUS-1',
          state: 'confirmed',
          year: 2025,
          year_of: 'created',
          confirmed_from: '2025-01-01',
          confirmed_to: undefined,
        },
      })
    },
  )

  it.each([
    ['issued', 'Odběratel'],
    ['received', 'Dodavatel'],
  ] as const)('the %s list is headed by the %s', async (direction, label) => {
    const wrapper = await mountTable(direction)

    expect(wrapper.text()).toContain(label)
  })

  it('shows the totals with and without VAT', async () => {
    const wrapper = await mountTable('issued')

    expect(wrapper.text()).toContain('100.00 CZK')
    expect(wrapper.text()).toContain('121.00 CZK')
  })

  it('opens a note of its own direction', async () => {
    const wrapper = await mountTable('received', ['DP1'])

    await wrapper.get('a.link').trigger('click')

    expect(mocks.goToCreditNote).toHaveBeenCalledWith('received', 'DP1')
  })

  it('shows an empty list', async () => {
    const wrapper = await mountTable('issued', [])

    expect(wrapper.text()).toContain('Žádné dobropisy nenalezeny')
  })
})
