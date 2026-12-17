import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import InvoicesBaseTable from '../InvoicesBaseTable.vue'

installQuasarPlugin()

vi.mock('@/composables/query/use-invoices-query', () => ({
  useInvoicesQuery: () => ({
    page: ref(1),
    pageSize: ref(10),
    filters: ref({
      paidRange: { from: null, to: null },
      paidState: null,
      paidMonth: null,
      paidYear: null,
    }),
  }),
}))
vi.mock('@/composables/use-app-router', () => ({
  useAppRouter: () => ({ goToInvoice: vi.fn() }),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ currentRoute: ref({}) }),
  useRoute: () => ({ params: {}, query: {} }),
}))

const invoice = (id: number, note: string | null) => ({
  id,
  code: `INV-${id}`,
  note,
  currency: 'CZK',
  is_manually_edited: false,
  customer: null,
  supplier: null,
})

const mountTable = async (direction: 'inbound' | 'outbound', notes: (string | null)[]) => {
  const rows = notes.map((n, i) => invoice(i + 1, n))
  const wrapper = mount(InvoicesBaseTable, {
    props: { direction, fetchInvoices: () => Promise.resolve(rows as never) },
    global: {
      stubs: {
        CustomerLink: true,
        InvoiceGridCard: true,
        InvoiceManualEditIcon: true,
        InvoiceEmailStatusIcon: true,
      },
    },
  })
  await flushPromises()
  return wrapper
}

describe.each(['outbound', 'inbound'] as const)('InvoicesBaseTable (%s)', (direction) => {
  it('shows the note column header', async () => {
    const wrapper = await mountTable(direction, ['x'])

    expect(wrapper.text()).toContain('Poznámka')
  })

  it('renders the note text with a title tooltip', async () => {
    const wrapper = await mountTable(direction, ['Hello note'])

    const cell = wrapper.find('td div[title]')
    expect(cell.text()).toBe('Hello note')
    expect(cell.attributes('title')).toBe('Hello note')
  })

  it('renders null note as empty cell', async () => {
    const wrapper = await mountTable(direction, [null])

    const cell = wrapper.find('td div[title]')
    expect(cell.text()).toBe('')
    expect(wrapper.text()).not.toMatch(/null|undefined/)
  })

  it('truncates long notes via class and keeps full text in the title', async () => {
    const long = 'A'.repeat(500)
    const wrapper = await mountTable(direction, [long])

    const cell = wrapper.find('td div[title]')
    expect(cell.classes()).toEqual(expect.arrayContaining(['truncate', 'max-w-xs']))
    expect(cell.attributes('title')).toBe(long)
  })
})
