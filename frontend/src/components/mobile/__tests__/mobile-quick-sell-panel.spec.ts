import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { OutboundWarehouseOrderSchema } from '@/client'
import MobileQuickSellPanel from '../MobileQuickSellPanel.vue'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const { findCode, getProducts, lookup, close, addAndPick, quickSell } = vi.hoisted(() => ({
  findCode: vi.fn(),
  getProducts: vi.fn(),
  lookup: vi.fn(),
  close: vi.fn(),
  addAndPick: vi.fn(),
  quickSell: { error: null as unknown as { value: string | null } },
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseFindCode: findCode,
  warehouseApiRoutesProductGetProducts: getProducts,
}))
vi.mock('@/composables/use-barcode-lookup', () => ({
  useBarcodeLookup: () => ({ lookup, loading: ref(false), error: ref(null) }),
}))
// the pick dialog has its own spec: here only what the panel hands over matters
vi.mock('../MobilePickFlow.vue', () => ({
  default: {
    name: 'MobilePickFlow',
    props: ['show', 'warehouseOrderCode', 'item', 'assign'],
    template: '<div data-test="pick-flow" />',
  },
}))
vi.mock('@/composables/use-quick-sell', () => ({
  useQuickSell: () => {
    quickSell.error = ref<string | null>(null)
    return { loading: ref(false), error: quickSell.error, close, addAndPick }
  },
}))

const makeOrder = (overrides: Partial<OutboundWarehouseOrderSchema> = {}) =>
  ({
    code: 'V1',
    state: 'started',
    is_quick: true,
    order: { code: 'OP1' },
    ...overrides,
  }) as unknown as OutboundWarehouseOrderSchema

const mountPanel = (order = makeOrder()) => mount(MobileQuickSellPanel, { props: { order } })

const scan = async (wrapper: ReturnType<typeof mountPanel>, code: string) => {
  await wrapper.get('input[data-test="scan-input"]').setValue(code)
  await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('MobileQuickSellPanel', () => {
  it.each([
    [{ is_quick: false }, false],
    [{ state: 'completed' }, false],
    [{ state: 'cancelled' }, false],
    [{ state: 'pending' }, true],
    [{ state: 'started' }, true],
  ])('%j -> panel shown: %s', (overrides, shown) => {
    const wrapper = mountPanel(makeOrder(overrides))
    expect(wrapper.find('[data-test="quick-sell-panel"]').exists()).toBe(shown)
  })

  it('scan of a warehouse item asks for an amount, add picks it and updates the order', async () => {
    findCode.mockResolvedValue({
      data: {
        data: {
          matches: [{ entity_type: 'warehouse_item', identifier: '7', code: 'W7', title: 'Šroub' }],
        },
      },
    })
    addAndPick.mockResolvedValue(makeOrder({ code: 'V1', state: 'started' }))
    const wrapper = mountPanel()

    await scan(wrapper, 'W7')
    expect(wrapper.get('[data-test="quick-sell-scanned"]').text()).toBe('Šroub')
    await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
    await flushPromises()

    expect(addAndPick).toHaveBeenCalledWith('V1', 7, 1)
    expect(wrapper.emitted('update:order')).toHaveLength(1)
    expect(wrapper.find('[data-test="quick-sell-scanned"]').exists()).toBe(false)
  })

  it.each([
    ['customer', [{ entity_type: 'customer', code: 'ASF' }], 'není zboží ani skladová položka'],
    ['nothing', [], 'není zboží ani skladová položka'],
  ])('shows a scanned code (%s) that is not goods inline', async (_name, matches, message) => {
    findCode.mockResolvedValue({ data: { data: { matches } } })
    const wrapper = mountPanel()

    await scan(wrapper, 'ASF')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain(message)
    expect(addAndPick).not.toHaveBeenCalled()
  })

  describe('fungible / batch goods', () => {
    const product = { name: 'Matice', code: 'P1', unit: 'ks', non_physical: false }

    const pickFlow = (wrapper: ReturnType<typeof mountPanel>) =>
      wrapper.findComponent({ name: 'MobilePickFlow' })

    it('scanned product barcode -> amount -> pick dialog with the requested amount', async () => {
      findCode.mockResolvedValue({
        data: { data: { matches: [{ entity_type: 'product', code: 'P1', title: 'Matice' }] } },
      })
      lookup.mockResolvedValue({ found: true, entity_type: 'product', product })
      const wrapper = mountPanel()

      await scan(wrapper, '8594000000011')
      expect(wrapper.get('[data-test="quick-sell-scanned"]').text()).toBe('Matice')
      await wrapper.get('input[data-test="amount-input"]').setValue('3')
      await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
      await flushPromises()

      const flow = pickFlow(wrapper)
      expect(flow.exists()).toBe(true)
      expect(flow.props('show')).toBe(true)
      expect(flow.props('warehouseOrderCode')).toBe('V1')
      expect(flow.props('item')).toMatchObject({ product, amount: '3', unit_of_measure: 'ks' })
      expect(addAndPick).not.toHaveBeenCalled()
    })

    it('the pick dialog adds and picks, updates the order and resets', async () => {
      findCode.mockResolvedValue({
        data: { data: { matches: [{ entity_type: 'product', code: 'P1' }] } },
      })
      lookup.mockResolvedValue({ found: true, entity_type: 'product', product })
      addAndPick.mockResolvedValue(makeOrder({ state: 'started' }))
      const wrapper = mountPanel()
      await scan(wrapper, 'P1')
      await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
      await flushPromises()

      const assign = pickFlow(wrapper).props('assign') as (id: number, a: number) => Promise<string>
      await expect(assign(42, 1)).resolves.toBeNull()
      pickFlow(wrapper).vm.$emit('confirm')
      await flushPromises()

      expect(addAndPick).toHaveBeenCalledWith('V1', 42, 1)
      expect(wrapper.emitted('update:order')).toHaveLength(1)
      expect(pickFlow(wrapper).exists()).toBe(false)
      expect(wrapper.find('[data-test="product-search"]').exists()).toBe(true)
    })

    it('the pick dialog gets the failure message to show inline', async () => {
      findCode.mockResolvedValue({
        data: { data: { matches: [{ entity_type: 'product', code: 'P1' }] } },
      })
      lookup.mockResolvedValue({ found: true, entity_type: 'product', product })
      addAndPick.mockImplementation(async () => {
        quickSell.error.value = 'Na položce je volných jen 1 ks'
        return undefined
      })
      const wrapper = mountPanel()
      await scan(wrapper, 'P1')
      await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
      await flushPromises()

      const assign = pickFlow(wrapper).props('assign') as (id: number, a: number) => Promise<string>
      await expect(assign(42, 9)).resolves.toBe('Na položce je volných jen 1 ks')
      expect(wrapper.emitted('update:order')).toBeUndefined()
    })

    it('scanned batch with one product selects it; with several it is an error', async () => {
      findCode.mockResolvedValue({
        data: { data: { matches: [{ entity_type: 'batch', identifier: '3', code: 'B3' }] } },
      })
      lookup.mockResolvedValueOnce({
        found: true,
        entity_type: 'batch',
        matching_items: [{ product }, { product }],
      })
      const wrapper = mountPanel()
      await scan(wrapper, 'B3')
      expect(wrapper.get('[data-test="quick-sell-scanned"]').text()).toBe('Matice')

      const other = mountPanel()
      lookup.mockResolvedValueOnce({
        found: true,
        entity_type: 'batch',
        matching_items: [{ product }, { product: { ...product, code: 'P2' } }],
      })
      await scan(other, 'B3')
      expect(other.get('[data-test="scan-error"]').text()).toContain('nemá na skladě')
    })

    it('a non-physical product (service) cannot be picked', async () => {
      findCode.mockResolvedValue({
        data: { data: { matches: [{ entity_type: 'product', code: 'S1', title: 'Doprava' }] } },
      })
      lookup.mockResolvedValue({
        found: true,
        entity_type: 'product',
        product: { ...product, non_physical: true },
      })
      const wrapper = mountPanel()

      await scan(wrapper, 'S1')

      expect(wrapper.get('[data-test="scan-error"]').text()).toContain('nelze vychystat')
      expect(wrapper.find('[data-test="quick-sell-scanned"]').exists()).toBe(false)
    })

    it('a product picked from the search results continues to the amount step', async () => {
      getProducts.mockResolvedValue({ data: { data: [product] } })
      const wrapper = mountPanel()

      await wrapper.get('input[data-test="product-search"]').setValue('mat')
      await new Promise((r) => setTimeout(r, 400))
      await flushPromises()
      await wrapper.get('[data-test="product-result"]').trigger('click')

      expect(getProducts).toHaveBeenCalledWith({ query: { search_term: 'mat', page_size: 20 } })
      expect(wrapper.get('[data-test="quick-sell-scanned"]').text()).toBe('Matice')
      expect(wrapper.get('[data-test="quick-sell-add"]').text()).toContain('Vybrat z lokací')
    })

    it('cancel returns to the search', async () => {
      findCode.mockResolvedValue({
        data: { data: { matches: [{ entity_type: 'product', code: 'P1' }] } },
      })
      lookup.mockResolvedValue({ found: true, entity_type: 'product', product })
      const wrapper = mountPanel()
      await scan(wrapper, 'P1')

      await wrapper.get('button:not([data-test])').trigger('click')

      expect(wrapper.find('[data-test="product-search"]').exists()).toBe(true)
    })
  })

  it('keeps the scanned item when adding fails, error stays inline', async () => {
    findCode.mockResolvedValue({
      data: { data: { matches: [{ entity_type: 'warehouse_item', identifier: '7', code: 'W7' }] } },
    })
    addAndPick.mockImplementation(async () => {
      quickSell.error.value = 'Na položce je volných jen 1 ks'
      return undefined
    })
    const wrapper = mountPanel()

    await scan(wrapper, 'W7')
    await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="quick-sell-scanned"]').exists()).toBe(true)
    expect(wrapper.get('[data-test="quick-sell-error"]').text()).toBe(
      'Na položce je volných jen 1 ks',
    )
  })

  it.each([
    [true, 1],
    [false, 0],
  ])('close succeeded=%s emits closed %s time(s)', async (succeeded, emitted) => {
    close.mockResolvedValue(succeeded)
    const wrapper = mountPanel()

    await wrapper.get('[data-test="quick-sell-close"]').trigger('click')
    await flushPromises()

    expect(close).toHaveBeenCalledWith('OP1')
    expect(wrapper.emitted('closed') ?? []).toHaveLength(emitted)
  })
})
