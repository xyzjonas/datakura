import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import MobileQuickSellProductSearch from '../MobileQuickSellProductSearch.vue'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const getProducts = vi.hoisted(() => vi.fn())
vi.mock('@/client', () => ({ warehouseApiRoutesProductGetProducts: getProducts }))

const physical = { name: 'Matice', code: 'P1', unit: 'ks', non_physical: false }
const service = { name: 'Doprava', code: 'S1', unit: 'ks', non_physical: true }

const search = async (wrapper: ReturnType<typeof mount>, value: string) => {
  await wrapper.get('input[data-test="product-search"]').setValue(value)
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('MobileQuickSellProductSearch', () => {
  it('lists physical products only and emits the chosen one', async () => {
    getProducts.mockResolvedValue({ data: { data: [physical, service] } })
    const wrapper = mount(MobileQuickSellProductSearch)

    await search(wrapper, 'a')
    const results = wrapper.findAll('[data-test="product-result"]')
    expect(results).toHaveLength(1)
    await results[0]!.trigger('click')

    expect(wrapper.emitted('select')).toEqual([[physical]])
  })

  it('tells when nothing was found and clears the list for an empty term', async () => {
    getProducts.mockResolvedValue({ data: { data: [] } })
    const wrapper = mount(MobileQuickSellProductSearch)

    await search(wrapper, 'zzz')
    expect(wrapper.find('[data-test="product-no-results"]').exists()).toBe(true)

    await search(wrapper, '')
    expect(wrapper.find('[data-test="product-no-results"]').exists()).toBe(false)
    expect(getProducts).toHaveBeenCalledTimes(1)
  })

  it('shows a failed search inline', async () => {
    getProducts.mockRejectedValue(new Error('boom'))
    const wrapper = mount(MobileQuickSellProductSearch)

    await search(wrapper, 'a')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain('nepodařilo vyhledat')
  })

  it('forwards a scanned code', async () => {
    const wrapper = mount(MobileQuickSellProductSearch)

    await wrapper.get('input[data-test="scan-input"]').setValue('8594000000011')
    await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')

    expect(wrapper.emitted('scan')).toEqual([['8594000000011']])
  })
})
