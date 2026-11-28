import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import InvoiceItemsTable from '../InvoiceItemsTable.vue'
import InvoiceManualEditIcon from '../InvoiceManualEditIcon.vue'

installQuasarPlugin()

const row = (id: number, overrides: Record<string, unknown> = {}) => ({
  created: '2026-04-01T10:00:00Z',
  changed: '2026-04-01T10:00:00Z',
  id,
  index: id,
  order_code: 'SORD-1',
  product_code: `SKU-${id}`,
  product_name: `Product ${id}`,
  unit: 'ks',
  amount: 3,
  unit_price: 33.33,
  // frozen order total, not amount x unit price
  total_price: 100,
  is_returned: false,
  ...overrides,
})

const mountTable = (items = [row(1), row(2, { amount: 1, unit_price: 10.5, total_price: 10.5 })]) =>
  mount(InvoiceItemsTable, { props: { items, currency: 'CZK' } })

const input = (wrapper: ReturnType<typeof mountTable>, test: string) =>
  wrapper.get(`[data-test="${test}"]`)

describe('InvoiceItemsTable', () => {
  it('shows the total as the cent exact sum of the rows', () => {
    const wrapper = mountTable()

    expect(wrapper.text()).toContain('110.50 CZK')
  })

  it('subtracts returned rows', () => {
    const wrapper = mountTable([row(1), row(2, { total_price: 0.5, is_returned: true })])

    expect(wrapper.text()).toContain('99.50 CZK')
  })

  it('previews an edited row, keeps untouched frozen totals and emits only changes', async () => {
    const wrapper = mountTable()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Upravit položky'))!
      .trigger('click')

    // nothing changed yet: the odd frozen 100.00 must stay (3 x 33.33 would be 99.99)
    expect(wrapper.get('[data-test="total-1"]').text()).toContain('100.00')

    await input(wrapper, 'amount-2').setValue('2')
    await input(wrapper, 'unit-price-2').setValue('0.335')

    expect(wrapper.get('[data-test="total-2"]').text()).toContain('0.68')
    expect(wrapper.get('[data-test="total-1"]').text()).toContain('100.00')
    expect(wrapper.text()).toContain('100.68 CZK')

    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Uložit položky'))!
      .trigger('click')

    expect(wrapper.emitted('save')).toEqual([[[{ id: 2, amount: 2, unit_price: 0.335 }]]])
  })

  it('cannot save without a change or with an invalid amount', async () => {
    const wrapper = mountTable()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Upravit položky'))!
      .trigger('click')
    const save = () => wrapper.findAll('button').find((b) => b.text().includes('Uložit položky'))!

    expect(save().attributes('disabled')).toBeDefined()

    await input(wrapper, 'amount-1').setValue('0')
    expect(save().attributes('disabled')).toBeDefined()

    await input(wrapper, 'amount-1').setValue('4')
    expect(save().attributes('disabled')).toBeUndefined()
  })

  it('cancel drops the draft', async () => {
    const wrapper = mountTable()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Upravit položky'))!
      .trigger('click')
    await input(wrapper, 'amount-2').setValue('50')
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Zrušit'))!
      .trigger('click')

    expect(wrapper.find('[data-test="amount-2"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('110.50 CZK')
  })
})

describe('InvoiceManualEditIcon', () => {
  it('renders the marker icon', () => {
    const wrapper = mount(InvoiceManualEditIcon)

    expect(wrapper.find('.q-icon').exists()).toBe(true)
  })
})
