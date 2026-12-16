import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import MobileQuickSellStart from '../MobileQuickSellStart.vue'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const { getCustomers, start } = vi.hoisted(() => ({ getCustomers: vi.fn(), start: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesCustomerGetCustomers: getCustomers }))
vi.mock('@/composables/use-quick-sell', () => ({
  useQuickSell: () => ({ loading: ref(false), error: ref<string | null>(null), start }),
}))

const scan = async (wrapper: ReturnType<typeof mount>, text: string) => {
  await wrapper.get('input[data-test="scan-input"]').setValue(text)
  await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')
  await flushPromises()
}

const customers = (...codes: string[]) => ({
  data: { data: codes.map((code) => ({ code, name: `N ${code}` })) },
})

beforeEach(() => {
  vi.clearAllMocks()
  start.mockResolvedValue(true)
})

describe('MobileQuickSellStart', () => {
  it.each([
    ['C1', ['C1', 'C10'], 'C1'], // exact code beats a partial match
    ['c1', ['C1'], 'C1'], // case-insensitive
    ['Novak', ['C7'], 'C7'], // single name match
  ])('scan %s starts the quick sale for %s', async (term, found, expected) => {
    getCustomers.mockResolvedValue(customers(...found))
    const wrapper = mount(MobileQuickSellStart)
    await scan(wrapper, term)
    expect(getCustomers).toHaveBeenCalledWith({ query: { search_term: term, page_size: 5 } })
    expect(start).toHaveBeenCalledWith(expected)
  })

  it.each([
    [customers(), 'Zákazník nebyl nalezen'],
    [customers('A', 'B'), 'Nalezeno více zákazníků'],
    [{ data: undefined }, 'Vyhledání zákazníka se nezdařilo'],
  ])('shows an inline error and starts nothing', async (response, message) => {
    getCustomers.mockResolvedValue(response)
    const wrapper = mount(MobileQuickSellStart)
    await scan(wrapper, 'xx')
    expect(start).not.toHaveBeenCalled()
    expect(wrapper.get('[data-test="scan-error"]').text()).toContain(message)
  })
})
