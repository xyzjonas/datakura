import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { OutboundWarehouseOrderSchema } from '@/client'
import IncludeAllToggle from '../../common/IncludeAllToggle.vue'
import ShowCompletedToggle from '../../common/ShowCompletedToggle.vue'
import MobilePager from '../MobilePager.vue'
import MobileWarehouseOrderCard from '../MobileWarehouseOrderCard.vue'
import MobileWarehouseOrderList from '../MobileWarehouseOrderList.vue'

installQuasarPlugin()

const order = (code: string) =>
  ({
    code,
    state: 'pending',
    created: '2026-01-15T10:30:00Z',
    remaining_amount: 1,
    total_amount: 2,
    order: { code: `P-${code}`, type: 'Outbound', customer: { name: 'C' } },
  }) as unknown as OutboundWarehouseOrderSchema

const mountList = (props: Record<string, unknown> = {}) =>
  mount(MobileWarehouseOrderList, {
    props: {
      kind: 'outbound',
      title: 'Výdejky',
      searchPlaceholder: 'Hledat',
      emptyLabel: 'Nic tu není',
      orders: [order('W-1'), order('W-2')],
      loading: false,
      pages: 1,
      page: 1,
      search: '',
      ...props,
    },
    global: { stubs: { MobileWarehouseOrderCard: true, RouterLink: true } },
  })

describe('MobileWarehouseOrderList', () => {
  it('renders one card per order', () => {
    const wrapper = mountList()
    expect(wrapper.findAllComponents(MobileWarehouseOrderCard)).toHaveLength(2)
    expect(wrapper.find('[data-test="mobile-order-empty"]').exists()).toBe(false)
  })

  it('shows the empty label only when nothing is loading and nothing was found', () => {
    expect(mountList({ orders: [] }).find('[data-test="mobile-order-empty"]').text()).toBe(
      'Nic tu není',
    )
    expect(
      mountList({ orders: [], loading: true }).find('[data-test="mobile-order-empty"]').exists(),
    ).toBe(false)
  })

  it.each([
    [1, false],
    [3, true],
  ])('with %s page(s) the pager is shown: %s', (pages, shown) => {
    const wrapper = mountList({ pages, page: 1 })
    expect(wrapper.findComponent(MobilePager).find('button').exists()).toBe(shown)
  })

  it('pager cannot go before the first or after the last page', () => {
    const first = mountList({ pages: 3, page: 1 }).findComponent(MobilePager)
    const [prev, next] = first.findAll('button')
    expect(prev.attributes('disabled')).toBeDefined()
    expect(next.attributes('disabled')).toBeUndefined()

    const last = mountList({ pages: 3, page: 3 }).findComponent(MobilePager)
    const [prev2, next2] = last.findAll('button')
    expect(prev2.attributes('disabled')).toBeUndefined()
    expect(next2.attributes('disabled')).toBeDefined()
  })

  it('pages forward through the model', async () => {
    const wrapper = mountList({ pages: 3, page: 1 })
    await wrapper.findComponent(MobilePager).findAll('button')[1].trigger('click')
    expect(wrapper.emitted('update:page')).toEqual([[2]])
  })

  it('toggles include-all through the model', async () => {
    const wrapper = mountList({ includeAll: false })
    const toggle = wrapper.findComponent(IncludeAllToggle)
    expect(toggle.props('modelValue')).toBe(false)
    await toggle.find('[data-test="include-all"]').trigger('click')
    expect(wrapper.emitted('update:includeAll')).toEqual([[true]])
  })

  it('toggles show-completed through the model for outbound orders', async () => {
    const wrapper = mountList({ showCompleted: false })
    const toggle = wrapper.findComponent(ShowCompletedToggle)
    expect(toggle.props('modelValue')).toBe(false)
    await toggle.find('[data-test="show-completed"]').trigger('click')
    expect(wrapper.emitted('update:showCompleted')).toEqual([[true]])
  })

  it('has no show-completed toggle for inbound orders', () => {
    expect(mountList({ kind: 'inbound' }).findComponent(ShowCompletedToggle).exists()).toBe(false)
  })
})
