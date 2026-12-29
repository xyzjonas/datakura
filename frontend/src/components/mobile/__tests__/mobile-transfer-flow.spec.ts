import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import MobileTransferFlow from '../MobileTransferFlow.vue'

installQuasarPlugin()
// mounted flows would keep ScanInput's focus timers alive past the test environment
enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  lookup: vi.fn(),
  info: vi.fn(),
  locations: vi.fn(),
  move: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesProductGetProductWarehouseInfo: mocks.info,
  warehouseApiRoutesWarehouseGetWarehouseLocations: mocks.locations,
  warehouseApiRoutesWarehouseCreateMovement: mocks.move,
}))

vi.mock('@/composables/use-barcode-lookup', () => ({
  useBarcodeLookup: () => ({ lookup: mocks.lookup }),
}))

const item = (over: Record<string, unknown> = {}) => ({
  id: 1,
  amount: 10,
  unit_of_measure: 'ks',
  tracking_level: 'FUNGIBLE',
  product: { code: 'P1', name: 'Šroub' },
  location: { code: 'A-01' },
  ...over,
})

const serialized = item({ id: 5, tracking_level: 'SERIALIZED_PACKAGE' })
const found = (over: Record<string, unknown>) => ({ found: true, ...over })
const locationHit = (code: string) => found({ entity_type: 'location', location: { code } })

const productHit = found({ entity_type: 'product', product: { code: 'P1', name: 'Šroub' } })

const scan = async (wrapper: VueWrapper, code: string) => {
  const input = wrapper.find('input')
  await input.setValue(code)
  await input.trigger('keydown.enter')
  await flushPromises()
}

const mountFlow = () => mount(MobileTransferFlow)

beforeEach(() => {
  vi.resetAllMocks()
  mocks.info.mockResolvedValue({
    data: {
      data: [{ locations: [{ items: [item(), item({ id: 2, location: { code: 'B-02' } })] }] }],
    },
  })
  mocks.locations.mockResolvedValue({ data: { data: [] } })
  mocks.move.mockResolvedValue({ response: { ok: true } })
})

describe('MobileTransferFlow', () => {
  it('unique item goes straight to destination and moves without amount', async () => {
    mocks.lookup
      .mockResolvedValueOnce(found({ entity_type: 'warehouse_item', warehouse_item: serialized }))
      .mockResolvedValueOnce(locationHit('C-03'))
    const w = mountFlow()
    await scan(w, 'ITEM')
    expect(w.find('[data-test="transfer-context"]').exists()).toBe(true)
    expect(w.text()).toContain('Cílové místo')

    await scan(w, 'C-03')
    expect(mocks.move).toHaveBeenCalledWith({ body: { item_id: 5, location_to_code: 'C-03' } })
    expect(w.find('[data-test="transfer-done"]').exists()).toBe(true)
  })

  it('fungible good needs source, amount and destination', async () => {
    mocks.lookup.mockResolvedValueOnce(productHit).mockResolvedValueOnce(locationHit('C-03'))
    const w = mountFlow()
    await scan(w, 'PROD')
    expect(w.text()).toContain('Aktuální místo')

    await scan(w, 'A-01')
    expect(w.find('input[data-test="amount-input"]').exists()).toBe(true)
    await w.find('input[data-test="amount-input"]').setValue(4)
    await w.find('[data-test="amount-confirm"]').trigger('click')
    expect(w.text()).toContain('Cílové místo')

    await scan(w, 'C-03')
    expect(mocks.move).toHaveBeenCalledWith({
      body: { item_id: 1, location_to_code: 'C-03', amount: 4 },
    })
    expect(w.text()).toContain('A-01 → C-03')
  })

  it('lists other locations once the item is known, without the chosen source', async () => {
    mocks.lookup.mockResolvedValueOnce(productHit)
    const w = mountFlow()
    await scan(w, 'PROD')
    expect(w.findAll('[data-test="other-location-row"]')).toHaveLength(2)

    await scan(w, 'A-01')
    const rows = w.findAll('[data-test="other-location-row"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('B-02')
  })

  it('hides other locations when there are none or the lookup fails', async () => {
    mocks.lookup.mockResolvedValue(
      found({ entity_type: 'warehouse_item', warehouse_item: serialized }),
    )
    mocks.info.mockResolvedValue({ data: { data: [{ locations: [{ items: [serialized] }] }] } })
    const w = mountFlow()
    await scan(w, 'ITEM')
    expect(w.find('[data-test="other-locations"]').exists()).toBe(false)

    mocks.info.mockRejectedValue(new Error('boom'))
    const w2 = mountFlow()
    await scan(w2, 'ITEM')
    expect(w2.text()).toContain('Cílové místo')
    expect(w2.find('[data-test="other-locations"]').exists()).toBe(false)
  })

  it.each([
    ['unknown barcode', { found: false }, 'nebyl nalezen'],
    ['a location', locationHit('A-01'), 'ne skladové místo'],
  ])('rejects %s at the item step', async (_n, response, message) => {
    mocks.lookup.mockResolvedValueOnce(response)
    const w = mountFlow()
    await scan(w, 'XYZ')
    expect(w.find('[data-test="scan-error"]').text()).toContain(message)
    expect(w.find('input').exists()).toBe(true)
  })

  it('errors when there is no stock at the scanned source location', async () => {
    mocks.lookup.mockResolvedValueOnce(productHit).mockResolvedValueOnce({ found: false })
    const w = mountFlow()
    await scan(w, 'PROD')
    await scan(w, 'Z-99')
    expect(w.find('[data-test="scan-error"]').text()).toContain("'Z-99'")
    expect(w.text()).toContain('Aktuální místo')
  })

  it.each([['0'], ['-3'], ['11']])('blocks confirming amount %s', async (value) => {
    mocks.lookup.mockResolvedValueOnce(productHit)
    const w = mountFlow()
    await scan(w, 'PROD')
    await scan(w, 'A-01')
    await w.find('input[data-test="amount-input"]').setValue(value)
    await flushPromises()
    expect(w.find('[data-test="amount-confirm"]').attributes('disabled')).toBeDefined()
  })

  it('errors when destination equals source', async () => {
    mocks.lookup
      .mockResolvedValueOnce(found({ entity_type: 'warehouse_item', warehouse_item: serialized }))
      .mockResolvedValueOnce(locationHit('A-01'))
    const w = mountFlow()
    await scan(w, 'ITEM')
    await scan(w, 'A-01')
    expect(w.find('[data-test="scan-error"]').text()).toContain('stejné')
    expect(mocks.move).not.toHaveBeenCalled()
  })

  it('errors on unknown destination', async () => {
    mocks.lookup
      .mockResolvedValueOnce(found({ entity_type: 'warehouse_item', warehouse_item: serialized }))
      .mockResolvedValueOnce({ found: false })
    const w = mountFlow()
    await scan(w, 'ITEM')
    await scan(w, 'NOPE')
    expect(w.find('[data-test="scan-error"]').text()).toContain("'NOPE'")
    expect(mocks.move).not.toHaveBeenCalled()
  })

  it('surfaces the API failure message', async () => {
    mocks.lookup
      .mockResolvedValueOnce(found({ entity_type: 'warehouse_item', warehouse_item: serialized }))
      .mockResolvedValueOnce(locationHit('C-03'))
    mocks.move.mockResolvedValue({
      response: { ok: false, statusText: 'Bad' },
      error: { error: { exception: 'Místo je plné' } },
    })
    const w = mountFlow()
    await scan(w, 'ITEM')
    await scan(w, 'C-03')
    expect(w.find('[data-test="scan-error"]').text()).toContain('Místo je plné')
    expect(w.find('[data-test="transfer-done"]').exists()).toBe(false)
  })

  it('"Další přesun" and the reset button return to the first step', async () => {
    mocks.lookup
      .mockResolvedValueOnce(found({ entity_type: 'warehouse_item', warehouse_item: serialized }))
      .mockResolvedValueOnce(found({ entity_type: 'warehouse_item', warehouse_item: serialized }))
      .mockResolvedValueOnce(locationHit('C-03'))
    const w = mountFlow()
    await scan(w, 'ITEM')
    await w.find('[data-test="transfer-reset"]').trigger('click')
    expect(w.text()).toContain('Čárový kód položky')

    await scan(w, 'ITEM')
    await scan(w, 'C-03')
    await w.find('[data-test="next-transfer"]').trigger('click')
    expect(w.text()).toContain('Čárový kód položky')
    expect(w.find('[data-test="transfer-context"]').exists()).toBe(false)
  })
})
