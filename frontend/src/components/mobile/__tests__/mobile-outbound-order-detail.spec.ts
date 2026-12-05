import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderSchema } from '@/client'

installQuasarPlugin()

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrder: vi.fn(),
  warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder: vi.fn(),
}))

import MobileOutboundOrderDetail from '../MobileOutboundOrderDetail.vue'

const item = (id: number, pending: boolean) => ({
  id,
  pending,
  amount: '2',
  unit_of_measure: 'ks',
  product: { name: `Produkt ${id}`, code: `P${id}` },
  changed: '2026-01-01T00:00:00Z',
  created: '2026-01-01T00:00:00Z',
})

const order = {
  code: 'WOUT-1',
  state: 'pending',
  created: '2026-01-01T10:00:00Z',
  remaining_amount: 3,
  total_amount: 10,
  order: { code: 'OUT-9', customer: { name: 'Zákazník s.r.o.' } },
  order_items: [item(1, true), item(2, false), item(3, true)],
} as unknown as OutboundWarehouseOrderSchema

const mountIt = (o: OutboundWarehouseOrderSchema = order) =>
  mount(MobileOutboundOrderDetail, {
    props: { order: o },
    global: {
      stubs: {
        MobileLabelPrintMode: { template: '<div data-test="print-mode" />' },
        MobileOutboundItemCard: { props: ['item'], template: '<div data-test="card" />' },
        OutboundWarehouseOrderStateBadge: true,
        OrderProgress: true,
        AuditLogDialog: true,
        'router-link': { template: '<a><slot /></a>' },
      },
    },
  })

describe('MobileOutboundOrderDetail', () => {
  it('shows header info and remaining / total', () => {
    const w = mountIt()
    expect(w.get('[data-test="order-code"]').text()).toBe('WOUT-1')
    expect(w.get('[data-test="customer"]').text()).toBe('Zákazník s.r.o.')
    expect(w.get('[data-test="progress-text"]').text()).toContain('3 / 10')
  })

  it('lists pending first and toggles the filters', async () => {
    const w = mountIt()
    expect(w.findAll('[data-test="card"]')).toHaveLength(3)
    await w.get('[data-test="toggle-done"]').trigger('click')
    expect(w.findAll('[data-test="card"]')).toHaveLength(2)
    await w.get('[data-test="toggle-pending"]').trigger('click')
    expect(w.findAll('[data-test="card"]')).toHaveLength(0)
    expect(w.text()).toContain('Žádné položky')
  })

  it.each([
    { itemsPending: false, toggle: 'toggle-done', label: 'Žádné položky k vychystání' },
    { itemsPending: true, toggle: 'toggle-pending', label: 'Žádné přiřazené položky' },
  ])('labels the empty bucket ($label)', async ({ itemsPending, toggle, label }) => {
    // all items in one bucket; hide that bucket so the empty one is shown
    const items = [item(1, itemsPending), item(2, itemsPending)]
    const w = mountIt({ ...order, order_items: items } as OutboundWarehouseOrderSchema)
    await w.get(`[data-test="${toggle}"]`).trigger('click')
    expect(w.get('[data-test="empty-label"]').text()).toBe(label)
  })

  it('keeps the generic label for an order without items', () => {
    const w = mountIt({ ...order, order_items: [] } as unknown as OutboundWarehouseOrderSchema)
    expect(w.get('[data-test="empty-label"]').text()).toBe('Žádné položky')
  })

  it.each([
    { name: 'a picked item has a barcode', picked: { primary_barcode: 'B1' }, shown: true },
    { name: 'the picked item has no barcode', picked: { primary_barcode: null }, shown: false },
    { name: 'nothing is picked yet', picked: undefined, shown: false },
  ])('print mode toggle: $name -> $shown', async ({ picked, shown }) => {
    const items = picked ? [{ ...item(2, false), warehouse_item: picked }] : [item(1, true)]
    const w = mountIt({ ...order, order_items: items } as unknown as OutboundWarehouseOrderSchema)
    const toggle = w.find('[data-test="print-mode-toggle"]')
    expect(toggle.exists()).toBe(shown)
    if (!shown) return
    await toggle.trigger('click')
    expect(w.find('[data-test="print-mode"]').exists()).toBe(true)
    expect(w.find('[data-test="card"]').exists()).toBe(false)
  })
})
