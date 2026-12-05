import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'

import CustomersView from '@/views/CustomersView.vue'

const getCustomers = vi.hoisted(() => vi.fn())

vi.mock('@/client', () => ({
  warehouseApiRoutesCustomerGetCustomers: getCustomers,
  warehouseApiRoutesCustomerCreateCustomer: vi.fn(),
  warehouseApiRoutesCustomerGroupsGetCustomerGroups: vi.fn().mockResolvedValue({ data: null }),
}))
vi.mock('@/composables/use-api', () => ({ useApi: () => ({ onResponse: vi.fn() }) }))
vi.mock('@/components/customer/CustomerUpsertDialog.vue', () => ({ default: { template: '<i/>' } }))
vi.mock('@/components/SearchInput.vue', () => ({ default: { template: '<i/>' } }))

const mountView = async (url: string) => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/customers', component: CustomersView },
      { path: '/c/:customerCode', name: 'customerDetail', component: { template: '<i/>' } },
    ],
  })
  router.push(url)
  await router.isReady()
  const wrapper = mount(CustomersView, {
    global: {
      plugins: [router],
      stubs: { 'q-table': { template: '<div><slot name="top-left" /></div>' }, 'q-toggle': true },
    },
  })
  await flushPromises()
  return { router, wrapper }
}

describe('CustomersView inactive toggle', () => {
  beforeEach(() => {
    getCustomers.mockReset()
    getCustomers.mockResolvedValue({ data: { count: 0, data: [] } })
  })

  it.each([
    ['/customers', true],
    ['/customers?inactive=1', false],
    ['/customers?inactive=0', true],
  ])('%s sends is_active=%s', async (url, isActive) => {
    await mountView(url)
    expect(getCustomers.mock.calls[0]![0].query.is_active).toBe(isActive)
  })

  it('persists toggle in query, drops page and refetches', async () => {
    const { router, wrapper } = await mountView('/customers?page=3')
    wrapper.findComponent({ name: 'q-toggle' }).vm.$emit('update:modelValue', true)
    await flushPromises()

    expect(router.currentRoute.value.query).toEqual({ inactive: '1' })
    expect(getCustomers.mock.calls.at(-1)![0].query.is_active).toBe(false)
  })
})
