import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import MobileStockAdjustFlow from '../MobileStockAdjustFlow.vue'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  lookup: vi.fn(),
  info: vi.fn(),
  create: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesProductGetProductWarehouseInfo: mocks.info,
  warehouseApiRoutesStockAdjustmentsCreateStockAdjustment: mocks.create,
}))

vi.mock('@/composables/use-barcode-lookup', () => ({
  useBarcodeLookup: () => ({ lookup: mocks.lookup }),
}))

const item = (over: Record<string, unknown> = {}) => ({
  id: 1,
  amount: 10,
  unit_of_measure: 'ks',
  tracking_level: 'SERIALIZED_PACKAGE',
  product: { code: 'P1', name: 'Šroub' },
  location: { code: 'A-01' },
  ...over,
})

const found = (over: Record<string, unknown>) => ({ found: true, ...over })
const itemHit = (over: Record<string, unknown> = {}) =>
  found({ entity_type: 'warehouse_item', warehouse_item: item(over) })

const scan = async (wrapper: VueWrapper, code: string) => {
  const input = wrapper.find('input')
  await input.setValue(code)
  await input.trigger('keydown.enter')
  await flushPromises()
}

const setCounted = async (wrapper: VueWrapper, value: number) => {
  await wrapper.find('input[data-test="amount-input"]').setValue(value)
}

const created = (status: string, delta: string) => ({
  response: { ok: true },
  data: { data: { status, delta, product_name: 'Šroub', unit_of_measure: 'ks' } },
})

beforeEach(() => {
  vi.resetAllMocks()
})

describe('MobileStockAdjustFlow', () => {
  it('scans an item, sends the counted difference as signed delta', async () => {
    mocks.lookup.mockResolvedValue(itemHit())
    mocks.create.mockResolvedValue(created('confirmed', '-3.0000'))
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'ITEM')
    expect(w.find('[data-test="adjust-context"]').text()).toContain('Šroub')
    await setCounted(w, 7)
    expect(w.find('[data-test="adjust-delta"]').text()).toContain('-3')
    await w.find('[data-test="adjust-confirm"]').trigger('click')
    await flushPromises()

    expect(mocks.create).toHaveBeenCalledWith({ body: { item_id: 1, delta: '-3', note: '' } })
    expect(w.find('[data-test="adjust-done"]').text()).toContain('Korekce provedena')
  })

  it('counting zero is a valid correction', async () => {
    mocks.lookup.mockResolvedValue(itemHit())
    mocks.create.mockResolvedValue(created('confirmed', '-10.0000'))
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'ITEM')
    await setCounted(w, 0)
    await w.find('[data-test="adjust-confirm"]').trigger('click')
    await flushPromises()

    expect(mocks.create).toHaveBeenCalledWith({ body: { item_id: 1, delta: '-10', note: '' } })
  })

  it('shows pending approval for users who cannot confirm', async () => {
    mocks.lookup.mockResolvedValue(itemHit())
    mocks.create.mockResolvedValue(created('pending', '2.0000'))
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'ITEM')
    await setCounted(w, 12)
    await w.find('[data-test="adjust-confirm"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-test="adjust-done"]').text()).toContain('Čeká na schválení')
    await w.find('[data-test="next-adjust"]').trigger('click')
    expect(w.find('[data-test="adjust-flow"] input').exists()).toBe(true)
  })

  it('cannot confirm an unchanged amount', async () => {
    mocks.lookup.mockResolvedValue(itemHit())
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'ITEM')

    expect(w.find('[data-test="adjust-confirm"]').attributes('disabled')).toBeDefined()
    expect(mocks.create).not.toHaveBeenCalled()
  })

  it('shows the backend error and stays on the count step', async () => {
    mocks.lookup.mockResolvedValue(itemHit())
    mocks.create.mockResolvedValue({
      response: { ok: false },
      error: { error: { exception: 'The adjustment would make the stock negative' } },
    })
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'ITEM')
    await setCounted(w, 11)
    await w.find('[data-test="adjust-confirm"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-test="adjust-error"]').text()).toContain('negative')
    expect(w.find('[data-test="adjust-done"]').exists()).toBe(false)
  })

  it.each([
    ['unknown code', null, 'nebyl nalezen'],
    [
      'location',
      found({ entity_type: 'location', location: { code: 'A-01' } }),
      'Naskenujte položku',
    ],
  ])('rejects a scanned %s', async (_name, lookupResult, message) => {
    mocks.lookup.mockResolvedValue(lookupResult)
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'X')

    expect(w.text()).toContain(message)
    expect(w.find('[data-test="adjust-context"]').exists()).toBe(false)
  })

  it('lets the worker choose when a product has several stock items', async () => {
    mocks.lookup.mockResolvedValue(
      found({ entity_type: 'product', product: { code: 'P1', name: 'Šroub' } }),
    )
    mocks.info.mockResolvedValue({
      data: {
        data: [
          {
            locations: [
              {
                items: [
                  item({ id: 1, tracking_level: 'FUNGIBLE' }),
                  item({ id: 2, tracking_level: 'FUNGIBLE', location: { code: 'B-02' } }),
                ],
              },
            ],
          },
        ],
      },
    })
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'P1')
    const choices = w.findAll('[data-test="choose-item"]')
    expect(choices).toHaveLength(2)
    await choices[1].trigger('click')

    expect(w.find('[data-test="adjust-context"]').text()).toContain('B-02')
  })

  it('product without any stock is refused', async () => {
    mocks.lookup.mockResolvedValue(
      found({ entity_type: 'product', product: { code: 'P1', name: 'Šroub' } }),
    )
    mocks.info.mockResolvedValue({ data: { data: [] } })
    const w = mount(MobileStockAdjustFlow)

    await scan(w, 'P1')

    expect(w.text()).toContain('není skladem')
  })
})
