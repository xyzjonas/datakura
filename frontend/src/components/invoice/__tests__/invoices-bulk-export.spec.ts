import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import InvoicesBulkExportButton from '../InvoicesBulkExportButton.vue'
import PaidPeriodSelect from '../PaidPeriodSelect.vue'
import SelectAllFilteredButton from '../SelectAllFilteredButton.vue'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ exportInvoices: vi.fn(), notify: vi.fn() }))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesInvoicesExportInvoices: mocks.exportInvoices,
}))
vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))
vi.mock('@/composables/query/use-invoices-query', () => ({
  useInvoicesQuery: () => ({ filterParams: ref({ paid_month: '2026-01' }) }),
}))

describe('InvoicesBulkExportButton', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
    mocks.exportInvoices.mockResolvedValue({ data: new Blob(['x']), response: undefined })
  })

  const mountButton = (selection: object, direction: 'inbound' | 'outbound' = 'outbound') =>
    mount(InvoicesBulkExportButton, { props: { selection: selection as never, direction } })

  it('is disabled while the selection holds invoices awaiting confirmation', () => {
    const wrapper = mountButton({ codes: ['A', 'B'], allFiltered: false, unconfirmed: 1, total: 2 })

    expect(wrapper.get('[data-test="bulk-export"]').attributes('disabled')).toBeDefined()
  })

  it('is enabled when every selected invoice is confirmed', () => {
    const wrapper = mountButton({ codes: ['A'], allFiltered: false, unconfirmed: 0, total: 1 })

    expect(wrapper.get('[data-test="bulk-export"]').attributes('disabled')).toBeUndefined()
  })

  it('is hidden without a selection', () => {
    const wrapper = mountButton({ codes: [], allFiltered: false, total: 0 })

    expect(wrapper.find('[data-test="bulk-export"]').exists()).toBe(false)
  })

  it('exports the selected codes', async () => {
    const wrapper = mountButton({ codes: ['A', 'B'], allFiltered: false, total: 50 })

    expect(wrapper.text()).toContain('(2)')
    await wrapper.find('[data-test="bulk-export"]').trigger('click')
    await flushPromises()

    expect(mocks.exportInvoices).toHaveBeenCalledWith({
      body: { codes: ['A', 'B'] },
      parseAs: 'blob',
    })
  })

  it('sends filters, not codes, for "all filtered"', async () => {
    const wrapper = mountButton({ codes: ['A'], allFiltered: true, total: 500 }, 'inbound')

    expect(wrapper.text()).toContain('(500)')
    await wrapper.find('[data-test="bulk-export"]').trigger('click')
    await flushPromises()

    expect(mocks.exportInvoices).toHaveBeenCalledWith({
      body: { filters: { direction: 'inbound', paid_month: '2026-01' } },
      parseAs: 'blob',
    })
  })

  it('notifies on error and downloads nothing', async () => {
    mocks.exportInvoices.mockResolvedValue({ error: { detail: 'x' } })
    const wrapper = mountButton({ codes: ['A'], allFiltered: false, total: 1 })

    await wrapper.find('[data-test="bulk-export"]').trigger('click')
    await flushPromises()

    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'negative' }))
    expect(URL.createObjectURL).not.toHaveBeenCalled()
  })
})

describe('SelectAllFilteredButton', () => {
  it('selects all filtered on click and shows the count', async () => {
    const wrapper = mount(SelectAllFilteredButton, {
      props: {
        modelValue: false,
        count: 123,
        'onUpdate:modelValue': (v: boolean) => wrapper.setProps({ modelValue: v }),
      },
    })

    expect(wrapper.text()).toContain('(123)')
    await wrapper.find('[data-test="select-all-filtered"]').trigger('click')

    expect(wrapper.props('modelValue')).toBe(true)
    expect(wrapper.text()).toContain('Vybráno všech 123')
  })
})

describe('PaidPeriodSelect', () => {
  it('offers the last 24 months and 10 years', () => {
    const wrapper = mount(PaidPeriodSelect)
    const selects = wrapper.findAllComponents({ name: 'QSelect' })

    expect(selects[0]!.props('options')).toHaveLength(24)
    expect(selects[1]!.props('options')).toHaveLength(10)
    const now = new Date()
    expect(selects[0]!.props('options')[0].value).toBe(
      `${now.getFullYear()}-${`${now.getMonth() + 1}`.padStart(2, '0')}`,
    )
    expect(selects[1]!.props('options')[0].value).toBe(now.getFullYear())
  })

  it('month options cross year boundaries without gaps', () => {
    const wrapper = mount(PaidPeriodSelect)
    const values: string[] = wrapper
      .findAllComponents({ name: 'QSelect' })[0]!
      .props('options')
      .map((o: { value: string }) => o.value)

    expect(new Set(values).size).toBe(24)
    const ordinal = (v: string) => Number(v.slice(0, 4)) * 12 + Number(v.slice(5))
    values.slice(1).forEach((v, i) => expect(ordinal(values[i]!) - ordinal(v)).toBe(1))
  })
})
