import { describe, expect, it } from 'vitest'
import type { OutboundOrderSchema } from '@/client'
import { getSelectableOutboundOrders } from '../outbound-invoice'

type Overrides = {
  code: string
  customer?: string
  currency?: string
  invoice?: boolean
  state?: string
  warehouse?: string[]
}

const make = ({
  code,
  customer = 'C1',
  currency = 'CZK',
  invoice = false,
  state = 'completed',
  warehouse = ['completed'],
}: Overrides) =>
  ({
    code,
    state,
    customer: { code: customer },
    document_currency: currency,
    invoice: invoice ? { code: 'INV' } : null,
    warehouse_orders: warehouse.map((s) => ({ state: s })),
  }) as unknown as OutboundOrderSchema

const codes = (orders: OutboundOrderSchema[]) => orders.map((o) => o.code)

describe('getSelectableOutboundOrders', () => {
  it.each([
    ['empty list', [], []],
    ['all ready', [make({ code: 'a' }), make({ code: 'b' })], ['a', 'b']],
    ['skips not ready', [make({ code: 'a', state: 'open', warehouse: ['open'] }), make({ code: 'b' })], ['b']],
    ['skips invoiced', [make({ code: 'a', invoice: true }), make({ code: 'b' })], ['b']],
    ['skips cancelled', [make({ code: 'a', state: 'cancelled' }), make({ code: 'b' })], ['b']],
    ['skips no warehouse orders', [make({ code: 'a', warehouse: [] }), make({ code: 'b' })], ['b']],
    ['skips partially completed', [make({ code: 'a', warehouse: ['completed', 'open'] }), make({ code: 'b' })], ['b']],
    ['first ready defines customer', [make({ code: 'a' }), make({ code: 'b', customer: 'C2' })], ['a']],
    ['first ready defines currency', [make({ code: 'a', currency: 'EUR' }), make({ code: 'b' })], ['a']],
    ['none ready', [make({ code: 'a', invoice: true }), make({ code: 'b', state: 'cancelled' })], []],
  ])('%s', (_name, orders, expected) => {
    expect(codes(getSelectableOutboundOrders(orders).selectable)).toEqual(expected)
  })

  it('uses explicit anchor', () => {
    const orders = [make({ code: 'a' }), make({ code: 'b', customer: 'C2' })]
    const result = getSelectableOutboundOrders(orders, orders[1])
    expect(result.anchor?.code).toBe('b')
    expect(codes(result.selectable)).toEqual(['b'])
  })

  it('has no anchor when nothing is ready', () => {
    expect(getSelectableOutboundOrders([make({ code: 'a', invoice: true })]).anchor).toBeUndefined()
  })
})
