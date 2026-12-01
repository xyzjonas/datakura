import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { InboundWarehouseOrderSchema, OutboundWarehouseOrderSchema } from '@/client'
import MobileWarehouseOrderCard from '../MobileWarehouseOrderCard.vue'

installQuasarPlugin()

const base = {
  code: 'W-001',
  state: 'pending',
  created: '2026-01-15T10:30:00Z',
  remaining_amount: 3,
  total_amount: 12,
  order: {
    code: 'ORD-9',
    type: 'Inbound',
    supplier: { name: 'Supplier s.r.o.' },
    customer: { name: 'Customer a.s.' },
  },
}

const mountCard = (
  kind: 'inbound' | 'outbound',
  order: Record<string, unknown> = base as Record<string, unknown>,
) =>
  mount(MobileWarehouseOrderCard, {
    props: {
      kind,
      order: order as unknown as InboundWarehouseOrderSchema | OutboundWarehouseOrderSchema,
    },
    global: {
      stubs: { RouterLink: RouterLinkStub, OrderProgress: true },
    },
  })

describe('MobileWarehouseOrderCard', () => {
  it('shows code, parent order, remaining / total and the supplier of a receipt', () => {
    const wrapper = mountCard('inbound')
    expect(wrapper.text()).toContain('W-001')
    expect(wrapper.find('[data-test="mobile-order-parent"]').text()).toBe('ORD-9')
    expect(wrapper.find('[data-test="mobile-order-partner"]').text()).toBe('Supplier s.r.o.')
    expect(wrapper.find('[data-test="mobile-order-remaining"]').text()).toBe('3 / 12')
    expect(wrapper.find('[data-test="mobile-order-created"]').text()).not.toBe('')
  })

  it('shows the customer for an issue note', () => {
    const wrapper = mountCard('outbound', {
      ...base,
      order: { ...base.order, type: 'Outbound' },
    })
    expect(wrapper.find('[data-test="mobile-order-partner"]').text()).toBe('Customer a.s.')
  })

  it('shows the customer for a receipt of returned goods', () => {
    const wrapper = mountCard('inbound', { ...base, order: { ...base.order, type: 'Outbound' } })
    expect(wrapper.find('[data-test="mobile-order-partner"]').text()).toBe('Customer a.s.')
  })

  it('falls back to a dash when the partner is missing', () => {
    const wrapper = mountCard('inbound', { ...base, order: { ...base.order, supplier: null } })
    expect(wrapper.find('[data-test="mobile-order-partner"]').text()).toBe('—')
  })

  it.each([
    ['inbound', 'warehouseInboundOrderDetail'],
    ['outbound', 'warehouseOutboundOrderDetail'],
  ] as const)('%s card links to %s', (kind, route) => {
    const link = mountCard(kind).findComponent(RouterLinkStub)
    expect(link.props('to')).toEqual({ name: route, params: { code: 'W-001' } })
  })
})
