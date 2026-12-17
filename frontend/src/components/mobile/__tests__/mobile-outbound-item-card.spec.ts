import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderItemSchema } from '@/client'

installQuasarPlugin()

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrder: vi.fn(),
  warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder: vi.fn(),
}))

import MobileOutboundItemCard from '../MobileOutboundItemCard.vue'

const make = (extra: object) =>
  ({
    id: 1,
    pending: true,
    amount: '4',
    unit_of_measure: 'ks',
    product: { name: 'Produkt', code: 'P1' },
    created: '2026-01-01T00:00:00Z',
    changed: '2026-01-01T00:00:00Z',
    ...extra,
  }) as unknown as OutboundWarehouseOrderItemSchema

const mountIt = (item: OutboundWarehouseOrderItemSchema) =>
  mount(MobileOutboundItemCard, {
    props: { index: 0, warehouseOrderCode: 'V-1', item },
    global: {
      stubs: {
        PickSuggestion: { props: ['item'], template: '<div data-test="suggestion" />' },
        MobilePickFlow: true,
        OffloadItemToChildOrderDialog: true,
        PrintItemLabelButton: true,
        UndoPickButton: { template: '<div data-test="undo-pick" />' },
        PackageTypeBadge: true,
        BatchCertificationBadges: true,
        CountryBadge: true,
      },
    },
  })

describe('MobileOutboundItemCard itinerary', () => {
  it('shows the suggested item and reserved amount', () => {
    const w = mountIt(
      make({ suggested_item: { id: 5, location: { code: 'A-1' } }, reserved_amount: '4' }),
    )
    expect(w.find('[data-test="suggestion"]').exists()).toBe(true)
    expect(w.get('[data-test="reserved"]').text()).toContain('4 ks')
    expect(w.find('[data-test="unavailable"]').exists()).toBe(false)
    expect(w.find('[data-test="pick"]').exists()).toBe(true)
  })

  it('marks unavailable rows and hides the pick button', () => {
    const w = mountIt(make({ unavailable: true, reserved_amount: '0', suggested_item: null }))
    expect(w.get('[data-test="unavailable"]').text()).toContain('NEDOSTUPNÉ')
    expect(w.find('[data-test="pick"]').exists()).toBe(false)
    expect(w.find('[data-test="suggestion"]').exists()).toBe(false)
    expect(w.find('[data-test="reserved"]').exists()).toBe(false)
  })

  it('shows no suggestion for picked rows', () => {
    const w = mountIt(make({ pending: false, suggested_item: { id: 5 }, reserved_amount: '4' }))
    expect(w.find('[data-test="suggestion"]').exists()).toBe(false)
  })
})

describe('MobileOutboundItemCard undo pick', () => {
  it.each([
    [{ pending: false, source_order_item_id: 3 }, true],
    [{ pending: false, source_order_item_id: null }, false],
    [{ pending: true, source_order_item_id: 3 }, false],
  ])('undo button for %j: %s', (extra, visible) => {
    const w = mountIt(make(extra))
    expect(w.find('[data-test="undo-pick"]').exists()).toBe(visible)
  })
})
