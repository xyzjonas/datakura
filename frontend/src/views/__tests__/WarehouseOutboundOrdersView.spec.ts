import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import WarehouseOutboundOrdersView from '@/views/WarehouseOutboundOrdersView.vue'
import ShowCompletedToggle from '@/components/common/ShowCompletedToggle.vue'
import IncludeAllToggle from '@/components/common/IncludeAllToggle.vue'

installQuasarPlugin()

const getOrders = vi.hoisted(() => vi.fn())
vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrders: getOrders,
}))
vi.mock('@/composables/use-app-settings', () => ({
  useAppSettings: () => ({ scannerMode: ref(false) }),
}))

const row = (code: string, completed: string | null) => ({
  code,
  state: completed ? 'completed' : 'pending',
  created: '2026-01-15T10:30:00Z',
  completed_date: completed,
  remaining_amount: 1,
  total_amount: 2,
  total_price_at_shipment: '0',
  order: { code: `P-${code}`, type: 'Outbound', state: 'submitted', customer: { code: 'C-1', name: 'Cust' } },
})

const mountView = async (query = '') => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      {
        path: '/wo/:code',
        name: 'warehouseOutboundOrderDetail',
        component: { template: '<div />' },
      },
      { path: '/o/:code', name: 'outboundOrderDetail', component: { template: '<div />' } },
      { path: '/m/:code', name: 'manufacturingOrderDetail', component: { template: '<div />' } },
      { path: '/c/:customerCode', name: 'customerDetail', component: { template: '<div />' } },
    ],
  })
  await router.push(`/${query}`)
  await router.isReady()
  const wrapper = mount(WarehouseOutboundOrdersView, {
    global: {
      plugins: [router],
      stubs: { OutboundWarehouseOrderGridCard: true },
      mocks: { $q: { screen: { lt: { sm: false } } } },
    },
  })
  await flushPromises()
  return { wrapper, router }
}

describe('WarehouseOutboundOrdersView', () => {
  beforeEach(() => {
    getOrders.mockReset()
    getOrders.mockResolvedValue({
      data: { data: [row('W-1', null), row('W-2', '2026-01-16T08:00:00Z')], count: 2 },
    })
  })

  it('shows columns in the requested order', async () => {
    const { wrapper } = await mountView()
    const headers = wrapper
      .findAll('thead th')
      .map((th) => th.text().replace(/arrow_upward|arrow_downward/, ''))
      .filter(Boolean)
    expect(headers).toEqual([
      'Kód',
      'Objednávka',
      'Odběratel',
      'Datum vytvoření',
      'Stav',
      'Expedováno',
      'Cena výdeje',
      'Datum ukončení výdeje',
    ])
  })

  it('shows a dash for unfinished and a date for completed orders', async () => {
    const { wrapper } = await mountView()
    const cells = wrapper.findAll('tbody tr').map((tr) => tr.findAll('td').at(-1)?.text())
    expect(cells[0]).toBe('—')
    expect(cells[1]).not.toBe('—')
  })

  it('sends no toggle params by default', async () => {
    await mountView()
    const query = getOrders.mock.calls[0][0].query
    expect(query.show_completed).toBeUndefined()
    expect(query.include_all).toBeUndefined()
  })

  it.each([
    ['?show_completed=1', { show_completed: true, include_all: undefined }],
    ['?include_all=1', { show_completed: undefined, include_all: true }],
    ['?show_completed=1&include_all=1', { show_completed: true, include_all: true }],
  ])('maps %s to request params', async (qs, expected) => {
    await mountView(qs)
    expect(getOrders.mock.calls[0][0].query).toMatchObject(expected)
  })

  it('refetches with show_completed after the toggle is switched', async () => {
    const { wrapper } = await mountView()
    await wrapper
      .findComponent(ShowCompletedToggle)
      .find('[data-test="show-completed"]')
      .trigger('click')
    await flushPromises()
    expect(getOrders.mock.calls.at(-1)?.[0].query.show_completed).toBe(true)
    expect(wrapper.findComponent(IncludeAllToggle).exists()).toBe(true)
  })
})
