import type { OutboundOrderSchema } from '@/client'
import {
  canGroupOutboundOrderForInvoice,
  createDefaultOutboundInvoiceForm,
  getOutboundInvoiceSelectionBlockReason,
  getSelectableOutboundOrders,
} from '@/components/order/outbound-invoice'
import { describe, expect, it, vi } from 'vitest'

const buildOrder = (overrides: Partial<OutboundOrderSchema> = {}): OutboundOrderSchema => {
  const code = overrides.code ?? 'SORD-0001'

  return {
    created: '2026-04-01T10:00:00Z',
    changed: '2026-04-01T10:00:00Z',
    code,
    external_code: null,
    description: null,
    note: null,
    currency: 'CZK',
    document_currency: 'CZK',
    exchange_rate: 1,
    type: 'Outbound',
    supplier: {
      created: '2026-04-01T10:00:00Z',
      changed: '2026-04-01T10:00:00Z',
      code: 'SUP-001',
      name: 'Supplier',
      customer_type: 'FIRMA',
      invoice_due_days: 0,
      group: {
        created: '2026-04-01T10:00:00Z',
        changed: '2026-04-01T10:00:00Z',
        code: 'GRP-001',
        name: 'Default',
      },
      discount_group: null,
      default_payment_method: null,
    },
    customer: {
      created: '2026-04-01T10:00:00Z',
      changed: '2026-04-01T10:00:00Z',
      code: 'CUS-001',
      name: 'Acme',
      customer_type: 'FIRMA',
      invoice_due_days: 21,
      group: {
        created: '2026-04-01T10:00:00Z',
        changed: '2026-04-01T10:00:00Z',
        code: 'GRP-001',
        name: 'Default',
      },
      discount_group: null,
      default_payment_method: {
        created: '2026-04-01T10:00:00Z',
        changed: '2026-04-01T10:00:00Z',
        id: 1,
        name: 'Bank transfer',
      },
    },
    items: [],
    shipping: {
      id: 1,
      shipping_type: null,
      created: '2026-04-01T10:00:00Z',
      changed: '2026-04-01T10:00:00Z',
    },
    state: 'submitted',
    warehouse_orders: [
      {
        created: '2026-04-01T10:00:00Z',
        changed: '2026-04-01T10:00:00Z',
        code: `WOUT-${code}`,
        order_code: code,
        state: 'completed',
        parent_order: null,
        child_orders: [],
      },
    ],
    credit_notes: [],
    return_warehouse_orders: [],
    invoice: null,
    requested_delivery_date: null,
    cancelled_date: null,
    fulfilled_date: null,
    warehouse_order_codes: [],
    ...overrides,
  }
}

describe('outbound invoice helpers', () => {
  it('creates default form from selected orders and customer due days', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-04-10T08:30:00Z'))

    const form = createDefaultOutboundInvoiceForm([buildOrder(), buildOrder({ code: 'SORD-0002' })])

    expect(form.order_codes).toEqual(['SORD-0001', 'SORD-0002'])
    expect(form.issued_date).toBe('2026-04-10')
    expect(form.due_date).toBe('2026-05-01')
    expect(form.payment_method_name).toBe('Bank transfer')
    expect(form.codes).toBe('SORD-0001, SORD-0002')
    expect(form.bank_account_id).toBeNull()

    vi.useRealTimers()
  })

  const completedWo = (state: string, completed_date: string | null) =>
    ({
      ...buildOrder().warehouse_orders![0],
      state,
      completed_date,
    }) as NonNullable<OutboundOrderSchema['warehouse_orders']>[number]

  it.each([
    ['latest completed wins', [['completed', '2026-04-03T10:00:00']], '2026-04-03'],
    [
      'max over several',
      [
        ['completed', '2026-04-03T10:00:00'],
        ['completed', '2026-04-08T10:00:00'],
        ['completed', '2026-04-05T10:00:00'],
      ],
      '2026-04-08',
    ],
    [
      'ignores cancelled',
      [
        ['completed', '2026-04-03T10:00:00'],
        ['cancelled', '2026-04-20T10:00:00'],
      ],
      '2026-04-03',
    ],
    [
      'ignores uncompleted',
      [
        ['completed', '2026-04-03T10:00:00'],
        ['started', null],
      ],
      '2026-04-03',
    ],
    ['falls back to today', [['started', null]], '2026-04-10'],
    ['falls back to today without výdejky', [], '2026-04-10'],
  ])('prefills DUZP: %s', (_name, wos, expected) => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-04-10T12:00:00'))
    const order = buildOrder({
      warehouse_orders: wos.map(([state, date]) =>
        completedWo(state as string, date as string | null),
      ),
    })

    expect(createDefaultOutboundInvoiceForm([order]).taxable_supply_date).toBe(expected)

    vi.useRealTimers()
  })

  it('prefills DUZP from the latest výdejka across selected orders', () => {
    const orders = [
      buildOrder({
        code: 'a',
        warehouse_orders: [completedWo('completed', '2026-04-02T10:00:00')],
      }),
      buildOrder({
        code: 'b',
        warehouse_orders: [completedWo('completed', '2026-04-06T10:00:00')],
      }),
    ]

    expect(createDefaultOutboundInvoiceForm(orders).taxable_supply_date).toBe('2026-04-06')
  })

  it('prefills the bank account of the customer default payment method', () => {
    const order = buildOrder()
    order.customer.default_payment_method!.bank_account_id = 7

    expect(createDefaultOutboundInvoiceForm([order]).bank_account_id).toBe(7)
  })

  it.each([
    [[null], undefined],
    [['EXT-1'], 'EXT-1'],
    [[null, 'EXT-2', 'EXT-3'], 'EXT-2'],
    [['', '  ', 'EXT-4'], 'EXT-4'],
    [['  EXT-5 ', 'EXT-6'], 'EXT-5'],
  ])('prefills external code from the first non-blank order code %j', (codes, expected) => {
    const orders = codes.map((external_code, i) => buildOrder({ code: `SORD-${i}`, external_code }))

    expect(createDefaultOutboundInvoiceForm(orders).external_code).toBe(expected)
  })

  it('blocks selection for incompatible outbound orders', () => {
    const anchorOrder = buildOrder()

    expect(
      getOutboundInvoiceSelectionBlockReason(buildOrder({ invoice: { code: 'INV-1' } as never })),
    ).toBe('already-invoiced')
    expect(getOutboundInvoiceSelectionBlockReason(buildOrder({ warehouse_orders: [] }))).toBe(
      'warehouse-not-completed',
    )
    expect(
      getOutboundInvoiceSelectionBlockReason(
        buildOrder({ customer: { ...anchorOrder.customer, code: 'CUS-002' } }),
        anchorOrder,
      ),
    ).toBe('different-customer')
    expect(
      getOutboundInvoiceSelectionBlockReason(buildOrder({ document_currency: 'EUR' }), anchorOrder),
    ).toBe('different-currency')
    expect(
      canGroupOutboundOrderForInvoice(
        buildOrder({
          code: 'SORD-0002',
          warehouse_orders: [
            {
              created: '2026-04-01T10:00:00Z',
              changed: '2026-04-01T10:00:00Z',
              code: 'WOUT-1',
              order_code: 'SORD-0002',
              state: 'completed',
              parent_order: null,
              child_orders: [],
            },
          ],
        }),
        anchorOrder,
      ),
    ).toBe(true)
  })
})

describe('cancelled warehouse orders', () => {
  const warehouseOrder = (state: string, index: number) => ({
    ...buildOrder().warehouse_orders![0],
    code: `WOUT-${index}`,
    state,
  })

  it.each([
    [['completed', 'cancelled'], null],
    [['cancelled', 'completed', 'cancelled'], null],
    [['cancelled'], 'warehouse-not-completed'],
    [['started', 'cancelled'], 'warehouse-not-completed'],
    [['pending', 'completed'], 'warehouse-not-completed'],
    [['completed', 'completed'], null],
  ])('warehouse orders %j -> block reason %s', (states, expected) => {
    const order = buildOrder({
      warehouse_orders: states.map(warehouseOrder) as OutboundOrderSchema['warehouse_orders'],
    })

    expect(getOutboundInvoiceSelectionBlockReason(order)).toBe(expected)
  })
})

describe('getSelectableOutboundOrders', () => {
  const notReady = (code: string) =>
    buildOrder({
      code,
      warehouse_orders: [{ ...buildOrder().warehouse_orders![0], state: 'open' }],
    })
  const otherCustomer = (code: string) =>
    buildOrder({ code, customer: { ...buildOrder().customer, code: 'CUS-002' } })

  it.each([
    ['empty list', [], []],
    ['all ready', [buildOrder({ code: 'a' }), buildOrder({ code: 'b' })], ['a', 'b']],
    ['skips not ready', [notReady('a'), buildOrder({ code: 'b' })], ['b']],
    [
      'skips invoiced',
      [buildOrder({ code: 'a', invoice: { code: 'I' } as never }), buildOrder({ code: 'b' })],
      ['b'],
    ],
    [
      'skips cancelled',
      [buildOrder({ code: 'a', state: 'cancelled' }), buildOrder({ code: 'b' })],
      ['b'],
    ],
    [
      'skips no warehouse orders',
      [buildOrder({ code: 'a', warehouse_orders: [] }), buildOrder({ code: 'b' })],
      ['b'],
    ],
    ['first ready defines customer', [buildOrder({ code: 'a' }), otherCustomer('b')], ['a']],
    [
      'first ready defines currency',
      [buildOrder({ code: 'a', document_currency: 'EUR' }), buildOrder({ code: 'b' })],
      ['a'],
    ],
    ['none ready', [notReady('a'), buildOrder({ code: 'b', state: 'cancelled' })], []],
  ])('%s', (_name, orders, expected) => {
    expect(getSelectableOutboundOrders(orders).selectable.map((o) => o.code)).toEqual(expected)
  })

  it('uses explicit anchor', () => {
    const orders = [buildOrder({ code: 'a' }), otherCustomer('b')]
    const result = getSelectableOutboundOrders(orders, orders[1])
    expect(result.anchor?.code).toBe('b')
    expect(result.selectable.map((o) => o.code)).toEqual(['b'])
  })

  it('has no anchor when nothing is ready', () => {
    expect(getSelectableOutboundOrders([notReady('a')]).anchor).toBeUndefined()
  })
})
