import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { InboundWarehouseOrderItemSchema } from '@/client'
import MobilePutawayFlow from '../MobilePutawayFlow.vue'

installQuasarPlugin()
// unmount so ScanInput timers never outlive the jsdom environment
enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  putaway: vi.fn(),
  locations: vi.fn(),
  lookup: vi.fn(),
  notify: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehousePutawayInboundWarehouseOrderItem: mocks.putaway,
  warehouseApiRoutesWarehouseGetWarehouseLocations: mocks.locations,
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (res: { ok: boolean; data?: unknown }) => (res.ok ? res.data : undefined),
  }),
}))
vi.mock('@/composables/use-barcode-lookup', () => ({
  useBarcodeLookup: () => ({
    lookup: mocks.lookup,
    loading: ref(false),
    error: ref(null),
  }),
}))
vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

const makeItem = (over: Partial<InboundWarehouseOrderItemSchema> = {}) =>
  ({
    id: 1,
    warehouse_item_id: 42,
    amount: '10',
    unit_of_measure: 'KS',
    tracking_level: 'FUNGIBLE',
    pending: true,
    product: { code: 'P1', name: 'Šroub' },
    ...over,
  }) as InboundWarehouseOrderItemSchema

const location = (code: string, is_putaway = false) => ({
  found: true,
  entity_type: 'location',
  location: { code, is_putaway, warehouse_name: 'W' },
})

const stockLocations = (rows: { code: string; stock_amount: number; is_putaway: boolean }[]) =>
  mocks.locations.mockImplementation(async (opts: { query: { stock_product_code?: string } }) => ({
    ok: true,
    data: {
      data: opts.query.stock_product_code
        ? rows.map((r) => ({ ...r, warehouse_name: 'W', unit_of_measure: 'KS' }))
        : [],
    },
  }))

const mountFlow = async (item = makeItem()) => {
  const wrapper = mount(MobilePutawayFlow, {
    props: { show: false, warehouseOrderCode: 'PR1', item },
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
  return wrapper
}

// real usage: the parent mounts the flow (v-if) with `show` already true
const mountOpened = async (item = makeItem()) => {
  const wrapper = mount(MobilePutawayFlow, {
    props: { show: true, warehouseOrderCode: 'PR1', item },
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })
  await flushPromises()
  return wrapper
}

const scan = async (wrapper: Awaited<ReturnType<typeof mountFlow>>, code: string) => {
  const input = wrapper.get('input[data-test="scan-input"]')
  await input.setValue(code)
  await input.trigger('keydown.enter')
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
  stockLocations([
    { code: 'A1', stock_amount: 12, is_putaway: false },
    { code: 'RECV', stock_amount: 3, is_putaway: true },
  ])
  mocks.putaway.mockResolvedValue({ ok: true, data: { data: { code: 'PR1' } } })
})

describe('MobilePutawayFlow', () => {
  it('lists existing locations grouped, receiving locations included and marked', async () => {
    const wrapper = await mountFlow()
    const text = wrapper.get('[data-test="putaway-locations"]').text()
    expect(text).toContain('A1')
    expect(text).toContain('12 KS')
    expect(text).toContain('RECV')
    expect(text).toContain('3 KS')
    expect(wrapper.findAll('[data-test="putaway-receiving-marker"]')).toHaveLength(1)
  })

  it('loads existing locations when mounted already open', async () => {
    const wrapper = await mountOpened()
    expect(mocks.locations).toHaveBeenCalledTimes(1)
    expect(wrapper.get('[data-test="putaway-locations"]').text()).toContain('A1')
  })

  it('shows the empty message when mounted already open and not stocked', async () => {
    stockLocations([])
    const wrapper = await mountOpened()
    expect(wrapper.find('[data-test="putaway-no-locations"]').exists()).toBe(true)
  })

  it('queries the same source as the desktop dialog', async () => {
    await mountFlow()
    expect(mocks.locations).toHaveBeenCalledWith({
      query: { stock_product_code: 'P1', page_size: 200 },
    })
  })

  it.each([
    ['only a receiving location', [{ code: 'RECV', stock_amount: 4, is_putaway: true }]],
    ['a single normal location', [{ code: 'A1', stock_amount: 4, is_putaway: false }]],
    [
      'several locations, largest first',
      [
        { code: 'SMALL', stock_amount: 1, is_putaway: false },
        { code: 'BIG', stock_amount: 9, is_putaway: false },
      ],
    ],
  ])('lists stock on %s', async (_name, rows) => {
    stockLocations(rows)
    const wrapper = await mountFlow()
    expect(wrapper.find('[data-test="putaway-no-locations"]').exists()).toBe(false)
    const text = wrapper.get('[data-test="putaway-locations"]').text()
    for (const row of rows) expect(text).toContain(row.code)
    if (rows.length > 1) expect(text.indexOf('BIG')).toBeLessThan(text.indexOf('SMALL'))
  })

  it('shows the empty message when the product is not stocked anywhere', async () => {
    stockLocations([])
    const wrapper = await mountFlow()
    expect(wrapper.find('[data-test="putaway-no-locations"]').exists()).toBe(true)
  })

  it('confirms serialized putaway right after the location scan', async () => {
    mocks.lookup.mockResolvedValue(location('B2'))
    const wrapper = await mountFlow(makeItem({ tracking_level: 'SERIALIZED_PACKAGE' }))

    await scan(wrapper, 'B2')

    expect(mocks.putaway).toHaveBeenCalledWith({
      path: { code: 'PR1', item_id: 42 },
      body: { new_location_code: 'B2' },
    })
    expect(wrapper.emitted('moved')).toEqual([[{ code: 'PR1' }]])
    expect(wrapper.emitted('update:show')).toEqual([[false]])
  })

  it('asks for the amount of fungible goods and sends the whole item without amount', async () => {
    mocks.lookup.mockResolvedValue(location('B2'))
    const wrapper = await mountFlow()

    await scan(wrapper, 'B2')
    expect(mocks.putaway).not.toHaveBeenCalled()
    expect(wrapper.get('[data-test="putaway-target"]').text()).toBe('B2')

    await wrapper.get('[data-test="putaway-confirm"]').trigger('click')
    await flushPromises()

    expect(mocks.putaway).toHaveBeenCalledWith({
      path: { code: 'PR1', item_id: 42 },
      body: { new_location_code: 'B2' },
    })
  })

  it('sends the amount for a partial putaway', async () => {
    mocks.lookup.mockResolvedValue(location('B2'))
    const wrapper = await mountFlow()
    await scan(wrapper, 'B2')

    await wrapper.get('input[data-test="amount-input"]').setValue('4')
    await wrapper.get('[data-test="putaway-confirm"]').trigger('click')
    await flushPromises()

    expect(mocks.putaway).toHaveBeenCalledWith({
      path: { code: 'PR1', item_id: 42 },
      body: { new_location_code: 'B2', amount: '4' },
    })
  })

  it.each(['0', '11', '-2'])('blocks confirmation of invalid amount %s', async (value) => {
    mocks.lookup.mockResolvedValue(location('B2'))
    const wrapper = await mountFlow()
    await scan(wrapper, 'B2')

    await wrapper.get('input[data-test="amount-input"]').setValue(value)

    expect(wrapper.get('[data-test="putaway-confirm"]').attributes('disabled')).toBeDefined()
  })

  it('shows an error for an unknown code and stays on the scan step', async () => {
    mocks.lookup.mockResolvedValue({ found: false })
    mocks.locations.mockResolvedValue({ data: { data: [] } })
    const wrapper = await mountFlow()

    await scan(wrapper, 'NOPE')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain('NOPE')
    expect(mocks.putaway).not.toHaveBeenCalled()
  })

  it('rejects a non-location barcode', async () => {
    mocks.lookup.mockResolvedValue({ found: true, entity_type: 'product', product: {} })
    const wrapper = await mountFlow()

    await scan(wrapper, 'PRODUCT-1')

    expect(wrapper.find('[data-test="scan-error"]').exists()).toBe(true)
    expect(mocks.putaway).not.toHaveBeenCalled()
  })

  it('rejects a receiving (putaway) location as the target', async () => {
    mocks.lookup.mockResolvedValue(location('RECV', true))
    const wrapper = await mountFlow()

    await scan(wrapper, 'RECV')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain('příjmové')
    expect(mocks.putaway).not.toHaveBeenCalled()
  })

  it('keeps the dialog open and reports an API failure', async () => {
    mocks.lookup.mockResolvedValue(location('B2'))
    mocks.putaway.mockResolvedValue({ ok: false })
    const wrapper = await mountFlow(makeItem({ tracking_level: 'SERIALIZED_PIECE' }))

    await scan(wrapper, 'B2')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain('nezdařilo')
    expect(wrapper.emitted('moved')).toBeUndefined()
  })
})
