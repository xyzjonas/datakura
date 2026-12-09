import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderSchema } from '@/client'
import type { ItinerarySort } from '@/utils/picking-itinerary'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({
  reoptimize: vi.fn(),
  offload: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseReoptimizeOutboundWarehouseOrder: mocks.reoptimize,
  warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder: mocks.offload,
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (r: unknown) => r }),
}))

import MobileOutboundItineraryBar from '../MobileOutboundItineraryBar.vue'

const row = (id: number, unavailable: boolean, amount = '2') => ({
  id,
  unavailable,
  amount,
  pending: true,
  index: id,
})

const makeOrder = (state: string, rows: ReturnType<typeof row>[]) =>
  ({ code: 'V-1', state, order_items: rows }) as unknown as OutboundWarehouseOrderSchema

const mountIt = (order: OutboundWarehouseOrderSchema) =>
  mount(MobileOutboundItineraryBar, {
    props: {
      order,
      sort: 'line' as ItinerarySort,
      hideUnavailable: false,
      'onUpdate:order': (o: OutboundWarehouseOrderSchema) => w.setProps({ order: o }),
      'onUpdate:sort': (v: ItinerarySort) => w.setProps({ sort: v }),
      'onUpdate:hideUnavailable': (v: boolean) => w.setProps({ hideUnavailable: v }),
    },
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })
let w: ReturnType<typeof mountIt>

beforeEach(() => {
  vi.clearAllMocks()
})

describe('MobileOutboundItineraryBar', () => {
  it.each([
    ['pending', true],
    ['started', true],
    ['completed', false],
    ['cancelled', false],
  ])('shows re-plan and move only for editable orders (%s)', (state, shown) => {
    w = mountIt(makeOrder(state, [row(1, true)]))
    expect(w.find('[data-test="reoptimize"]').exists()).toBe(shown)
    expect(w.find('[data-test="move-unavailable"]').exists()).toBe(shown)
  })

  it('re-plans via the API and replaces the order', async () => {
    const next = makeOrder('pending', [row(9, false)])
    mocks.reoptimize.mockResolvedValue({ data: next })
    w = mountIt(makeOrder('pending', [row(1, true)]))
    await w.get('[data-test="reoptimize"]').trigger('click')
    await flushPromises()
    expect(mocks.reoptimize).toHaveBeenCalledWith({ path: { code: 'V-1' } })
    expect(w.props('order')).toEqual(next)
  })

  it('toggles sort and hide-unavailable', async () => {
    w = mountIt(makeOrder('pending', [row(1, true)]))
    await w.get('[data-test="toggle-sort"]').trigger('click')
    expect(w.props('sort')).toBe('location')
    await w.get('[data-test="toggle-sort"]').trigger('click')
    expect(w.props('sort')).toBe('line')
    await w.get('[data-test="toggle-unavailable"]').trigger('click')
    expect(w.props('hideUnavailable')).toBe(true)
  })

  it('shows the unavailable count and disables the actions without unavailable rows', () => {
    w = mountIt(makeOrder('pending', [row(1, true), row(2, true), row(3, false)]))
    expect(w.get('[data-test="toggle-unavailable"]').text()).toContain('(2)')
    expect(w.get('[data-test="move-unavailable"]').attributes('disabled')).toBeUndefined()

    w = mountIt(makeOrder('pending', [row(3, false)]))
    expect(w.get('[data-test="toggle-unavailable"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-test="move-unavailable"]').attributes('disabled')).toBeDefined()
  })

  it('moves all unavailable rows with their whole amount after confirmation', async () => {
    const next = makeOrder('pending', [row(3, false)])
    mocks.offload.mockResolvedValue({ data: next })
    w = mountIt(makeOrder('pending', [row(1, true, '2'), row(2, true, '3.5'), row(3, false)]))
    await w.get('[data-test="move-confirm"]').trigger('click')
    await flushPromises()
    expect(mocks.offload).toHaveBeenCalledWith({
      path: { code: 'V-1' },
      body: {
        items: [
          { item_id: 1, amount: 2 },
          { item_id: 2, amount: 3.5 },
        ],
      },
    })
    expect(w.props('order')).toEqual(next)
  })

  it('does not call the API when the dialog is cancelled', async () => {
    w = mountIt(makeOrder('pending', [row(1, true)]))
    await w.get('[data-test="move-cancel"]').trigger('click')
    expect(mocks.offload).not.toHaveBeenCalled()
  })
})
