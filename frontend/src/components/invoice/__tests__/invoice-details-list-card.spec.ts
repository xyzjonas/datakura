import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import InvoiceDetailsListCard from '@/components/invoice/InvoiceDetailsListCard.vue'

const makeInvoice = (overrides: Record<string, unknown> = {}) => ({
  code: 'INV-001',
  issued_date: '2026-04-01',
  due_date: '2026-04-20',
  payment_method: { id: 1, name: 'Bank transfer' },
  external_code: null,
  taxable_supply_date: '2026-03-31',
  paid_date: null,
  currency: 'CZK',
  outbound_orders: [
    {
      code: 'SORD-1',
      items: [{ total_price: 100 }, { total_price: 50.5 }],
    },
    { code: 'SORD-2', items: [{ total_price: 10 }] },
  ],
  inbound_orders: [],
  ...overrides,
})

const mountCard = (invoice: ReturnType<typeof makeInvoice>) =>
  mount(InvoiceDetailsListCard, {
    props: { invoice: invoice as never },
    global: {
      stubs: {
        ForegroundPanel: { template: '<div><slot name="header" /><slot /></div>' },
        QList: { template: '<div><slot /></div>' },
        QItem: { template: '<div><slot /></div>' },
        QItemSection: { template: '<div><slot /></div>' },
        CopyToClipBoardButton: { template: '<i data-test="copy" />' },
      },
    },
  })

describe('InvoiceDetailsListCard', () => {
  it('renders the header and core rows', () => {
    const wrapper = mountCard(makeInvoice())
    expect(wrapper.text()).toContain('INFORMACE O DOKLADU')
    expect(wrapper.get('[data-test="invoice-code"]').text()).toBe('INV-001')
    expect(wrapper.get('[data-test="invoice-issued-date"]').text()).toBe('2026-04-01')
    expect(wrapper.get('[data-test="invoice-due-date"]').text()).toBe('2026-04-20')
    expect(wrapper.get('[data-test="invoice-taxable-supply-date"]').text()).toBe('2026-03-31')
    expect(wrapper.get('[data-test="invoice-payment-method"]').text()).toBe('Bank transfer')
  })

  it.each([
    ['external_code', 'EXT-1', 'invoice-external-code'],
    ['paid_date', '2026-04-24', 'invoice-paid-date'],
  ])('shows optional row %s only when set', (field, value, testId) => {
    expect(mountCard(makeInvoice()).find(`[data-test="${testId}"]`).exists()).toBe(false)
    const wrapper = mountCard(makeInvoice({ [field]: value }))
    expect(wrapper.get(`[data-test="${testId}"]`).text()).toBe(value)
  })

  it.each([
    ['payment_method', null, 'invoice-payment-method'],
    ['taxable_supply_date', null, 'invoice-taxable-supply-date'],
    ['issued_date', null, 'invoice-issued-date'],
    ['due_date', null, 'invoice-due-date'],
  ])('renders "-" when %s is missing', (field, value, testId) => {
    const wrapper = mountCard(makeInvoice({ [field]: value }))
    expect(wrapper.get(`[data-test="${testId}"]`).text()).toBe('-')
  })

  it.each([
    ['CZK', '160.50 CZK'],
    ['EUR', '160.50 EUR'],
  ])('formats order count and total in %s', (currency, expected) => {
    const wrapper = mountCard(makeInvoice({ currency }))
    expect(wrapper.get('[data-test="invoice-currency"]').text()).toBe(currency)
    expect(wrapper.get('[data-test="invoice-order-count"]').text()).toBe('2')
    expect(wrapper.get('[data-test="invoice-total"]').text()).toBe(expected)
  })

  it('uses inbound orders and zero total when there are no orders', () => {
    const inbound = mountCard(
      makeInvoice({ outbound_orders: [], inbound_orders: [{ code: 'IORD-1', items: [] }] }),
    )
    expect(inbound.get('[data-test="invoice-order-count"]').text()).toBe('1')
    const empty = mountCard(makeInvoice({ outbound_orders: [], inbound_orders: [] }))
    expect(empty.get('[data-test="invoice-order-count"]').text()).toBe('0')
    expect(empty.get('[data-test="invoice-total"]').text()).toBe('0.00 CZK')
  })
})
