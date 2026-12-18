import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { OutboundWarehouseOrderItemSchema } from '@/client'

installQuasarPlugin()
// unmount so ScanInput timers never outlive the jsdom environment
enableAutoUnmount(afterEach)

const lookupMock = vi.fn()
const assignMock = vi.fn()
const infoMock = vi.fn()

vi.mock('@/client', () => ({
  warehouseApiRoutesProductGetProductWarehouseInfo: (...a: unknown[]) => infoMock(...a),
  warehouseApiRoutesWarehouseAssignOutboundWarehouseOrderItem: (...a: unknown[]) =>
    assignMock(...a),
}))
const onResponseMock = vi.hoisted(() => vi.fn((r: { data: unknown }) => r.data))
vi.mock('@/composables/use-api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/composables/use-api')>()),
  useApi: () => ({ onResponse: onResponseMock }),
}))

const mismatchResponse = (code: string) => ({
  data: undefined,
  error: { error: { error_code: code, message: 'm', exception: 'e' } },
})
vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printBarcode: vi.fn() }),
}))
vi.mock('@/composables/use-barcode-lookup', () => ({
  useBarcodeLookup: () => ({ lookup: lookupMock, loading: ref(false), error: ref(null) }),
}))

import MobilePickFlow from '../MobilePickFlow.vue'

const product = { name: 'Matice', code: 'P1', unit: 'ks' }

const stock = (
  id: number,
  amount: number,
  level: string,
  location: string,
  certification: { id: number; code: string } | null = null,
) => ({
  id,
  amount,
  unit_of_measure: 'ks',
  tracking_level: level,
  product,
  location: { code: location, warehouse_name: 'Sklad' },
  batch: certification ? { id: 1, certification } : null,
  primary_barcode: `BC-${id}`,
})

const orderItem = (patch: Partial<OutboundWarehouseOrderItemSchema> = {}) =>
  ({
    id: 7,
    amount: '5',
    unit_of_measure: 'ks',
    product,
    desired_package_type_name: null,
    desired_batch_code: null,
    required_origin_country: null,
    ...patch,
  }) as unknown as OutboundWarehouseOrderItemSchema

const stubs = {
  QDialog: { template: '<div><slot /></div>' },
  QCard: { template: '<div><slot /></div>' },
  QInnerLoading: true,
  PackageTypeBadge: true,
  BatchCertificationBadges: true,
  CountryBadge: true,
}

const mountIt = async (candidates: unknown[], item = orderItem()) => {
  infoMock.mockResolvedValue({ data: { data: [{ locations: [{ items: candidates }] }] } })
  assignMock.mockResolvedValue({ data: { ok: true } })
  const wrapper = mount(MobilePickFlow, {
    props: { warehouseOrderCode: 'W1', item, show: false },
    global: { stubs },
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
  return wrapper
}

type Wrapper = Awaited<ReturnType<typeof mountIt>>

const scan = async (wrapper: Wrapper, code: string, result: unknown) => {
  lookupMock.mockResolvedValue(result)
  await wrapper.get('input[data-test="scan-input"]').setValue(code)
  await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')
  await flushPromises()
}

const asItem = (i: unknown) => ({ found: true, entity_type: 'warehouse_item', warehouse_item: i })

beforeEach(() => {
  vi.clearAllMocks()
})

describe('MobilePickFlow', () => {
  it('lists available locations and the requested amount', async () => {
    const w = await mountIt([stock(1, 3, 'FUNGIBLE', 'A-1'), stock(2, 9, 'FUNGIBLE', 'B-2')])
    expect(w.findAll('[data-test="location"]')).toHaveLength(2)
    expect(w.get('[data-test="requested"]').text()).toContain('5')
  })

  it.each([
    ['unknown code', { found: false }, 'nebyl nalezen'],
    [
      'wrong product (warehouse item)',
      asItem({ ...stock(9, 1, 'SERIALIZED_PIECE', 'A'), product: { name: 'X', code: 'P2' } }),
      'Špatný produkt',
    ],
    [
      'wrong product (product barcode)',
      { found: true, entity_type: 'product', product: { name: 'X', code: 'P2' } },
      'Špatný produkt',
    ],
    [
      'batch of another product',
      { found: true, entity_type: 'batch', matching_items: [] },
      'Špatný produkt',
    ],
    ['a location', { found: true, entity_type: 'location', location: { code: 'A-1' } }, 'lokace'],
  ])('shows an immediate error for %s and stays on the scan step', async (_n, result, text) => {
    const w = await mountIt([stock(1, 3, 'FUNGIBLE', 'A-1')])
    await scan(w, 'XYZ', result)
    expect(w.get('[data-test="scan-error"]').text()).toContain(text)
    expect(assignMock).not.toHaveBeenCalled()
    expect(w.find('[data-test="scan-input"]').exists()).toBe(true)
  })

  it('auto-confirms a serialized item that fits the request', async () => {
    const w = await mountIt([])
    await scan(w, 'BC-1', asItem(stock(1, 5, 'SERIALIZED_PACKAGE', 'A-1')))
    expect(assignMock).toHaveBeenCalledWith(
      expect.objectContaining({
        path: { code: 'W1', item_id: 7 },
        body: { warehouse_item_id: 1, amount: null },
      }),
    )
    expect(w.emitted('confirm')).toHaveLength(1)
  })

  it('auto-confirms a serialized item smaller than the request (partial pick, no prompt)', async () => {
    const w = await mountIt([])
    await scan(w, 'BC-1', asItem(stock(1, 3, 'SERIALIZED_PACKAGE', 'A-1')))
    expect(assignMock).toHaveBeenCalledWith(
      expect.objectContaining({ body: { warehouse_item_id: 1, amount: null } }),
    )
    expect(w.emitted('confirm')).toHaveLength(1)
  })

  it('prompts for unpacking when the package is larger than requested', async () => {
    const w = await mountIt([])
    await scan(w, 'BC-1', asItem(stock(1, 20, 'SERIALIZED_PACKAGE', 'A-1')))
    expect(assignMock).not.toHaveBeenCalled()
    expect(w.get('[data-test="unpack-prompt"]').text()).toContain('5')
    expect(w.get('[data-test="unpack-prompt"]').text()).toContain('20')

    await w.get('[data-test="confirm-serialized"]').trigger('click')
    await flushPromises()
    expect(assignMock).toHaveBeenCalledWith(
      expect.objectContaining({ body: { warehouse_item_id: 1, amount: '5' } }),
    )
    expect(w.emitted('confirm')).toHaveLength(1)
  })

  it('requires acknowledgement for unrequested certified goods', async () => {
    const w = await mountIt([])
    await scan(w, 'BC-1', asItem(stock(1, 5, 'SERIALIZED_PACKAGE', 'A-1', { id: 1, code: 'CERT' })))
    expect(assignMock).not.toHaveBeenCalled()
    expect(w.find('[data-test="unrequested-certification-warning"]').exists()).toBe(true)
    expect(w.get('[data-test="confirm-serialized"]').attributes('disabled')).toBeDefined()
  })

  describe('assign errors', () => {
    it('shows an inline error without a toast for a requirement mismatch', async () => {
      const w = await mountIt([])
      assignMock.mockResolvedValue(mismatchResponse('WAR_0005'))
      await scan(w, 'BC-1', asItem(stock(1, 5, 'SERIALIZED_PACKAGE', 'A-1')))
      expect(onResponseMock).toHaveBeenCalledWith(expect.anything(), { hideNotification: true })
      expect(w.get('[data-test="scan-error"]').text()).toContain('nesplňuje požadavky')
      expect(w.emitted('confirm')).toBeUndefined()
      expect(w.find('input[data-test="scan-input"]').exists()).toBe(true)
    })

    it.each([
      ['WAR_0007', 'není navržená'],
      ['WAR_0008', 'rezervována pro jinou'],
      ['WAR_0009', 'již přiřazena'],
      ['WAR_0010', 'typ obalu'],
      ['WAR_0011', 'jinou šarži'],
    ])('shows a specific inline message for %s', async (code, text) => {
      const w = await mountIt([])
      assignMock.mockResolvedValue(mismatchResponse(code))
      await scan(w, 'BC-1', asItem(stock(1, 5, 'SERIALIZED_PACKAGE', 'A-1')))
      expect(onResponseMock).toHaveBeenCalledWith(expect.anything(), { hideNotification: true })
      expect(w.get('[data-test="scan-error"]').text()).toContain(text)
      expect(w.emitted('confirm')).toBeUndefined()
    })

    it('clears the inline error on the next scan', async () => {
      const w = await mountIt([])
      assignMock.mockResolvedValue(mismatchResponse('WAR_0005'))
      await scan(w, 'BC-1', asItem(stock(1, 5, 'SERIALIZED_PACKAGE', 'A-1')))
      assignMock.mockResolvedValue({ data: { ok: true } })
      await scan(w, 'BC-2', asItem(stock(2, 5, 'SERIALIZED_PACKAGE', 'A-1')))
      expect(w.find('[data-test="scan-error"]').exists()).toBe(false)
      expect(w.emitted('confirm')).toHaveLength(1)
    })

    it('shows an inline Czech error without a toast when unpacking is disabled', async () => {
      const w = await mountIt([])
      assignMock.mockResolvedValue(mismatchResponse('WAR_0006'))
      await scan(w, 'BC-1', asItem(stock(1, 20, 'SERIALIZED_PACKAGE', 'A-1')))
      await w.get('[data-test="confirm-serialized"]').trigger('click')
      await flushPromises()
      expect(onResponseMock).toHaveBeenCalledWith(expect.anything(), { hideNotification: true })
      expect(w.get('[data-test="scan-error"]').text()).toContain(
        `Produkt ${product.code} nelze rozbalit - vyberte celé balení.`,
      )
      expect(w.emitted('confirm')).toBeUndefined()
    })

    it.each([['WAR_0000'], ['WAR_0001']])('keeps the toast for error %s', async (code) => {
      const w = await mountIt([])
      assignMock.mockResolvedValue(mismatchResponse(code))
      await scan(w, 'BC-1', asItem(stock(1, 5, 'SERIALIZED_PACKAGE', 'A-1')))
      expect(onResponseMock).toHaveBeenCalledWith(expect.anything())
      expect(onResponseMock).not.toHaveBeenCalledWith(expect.anything(), {
        hideNotification: true,
      })
      expect(w.find('[data-test="scan-error"]').exists()).toBe(false)
    })
  })

  describe('bulk goods', () => {
    const candidates = () => [stock(1, 3, 'FUNGIBLE', 'A-1'), stock(2, 9, 'FUNGIBLE', 'B-2')]
    const productScan = { found: true, entity_type: 'product', product }

    it('asks for the location, then the amount, then assigns', async () => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      expect(assignMock).not.toHaveBeenCalled()
      expect(w.find('[data-test="location-choice"]').exists()).toBe(true)

      await scan(w, 'b-2', { found: false })
      expect(w.find('input[data-test="amount-input"]').exists()).toBe(true)
      // default = min(requested, stock)
      expect((w.get('input[data-test="amount-input"]').element as HTMLInputElement).value).toBe('5')

      await w.get('[data-test="confirm-bulk"]').trigger('click')
      await flushPromises()
      expect(assignMock).toHaveBeenCalledWith(
        expect.objectContaining({ body: { warehouse_item_id: 2, amount: '5' } }),
      )
    })

    it('rejects a location without stock', async () => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      await scan(w, 'Z-9', { found: false })
      expect(w.get('[data-test="scan-error"]').text()).toContain('Z-9')
      expect(w.find('input[data-test="amount-input"]').exists()).toBe(false)
    })

    it('resolves a location alias scan to the stocked location', async () => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      await scan(w, 'C-A-1', { found: true, entity_type: 'location', location: { code: 'A-1' } })
      expect(w.find('input[data-test="amount-input"]').exists()).toBe(true)
    })

    it('rejects a location alias without stock of the product', async () => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      await scan(w, 'C-Z-9', { found: true, entity_type: 'location', location: { code: 'Z-9' } })
      expect(w.get('[data-test="scan-error"]').text()).toContain('Na lokaci Z-9')
      expect(w.find('input[data-test="amount-input"]').exists()).toBe(false)
    })

    it('resolves a location barcode that differs from the code', async () => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      await scan(w, '8590001', { found: true, entity_type: 'location', location: { code: 'A-1' } })
      expect(w.find('input[data-test="amount-input"]').exists()).toBe(true)
      // only 3 in stock at A-1 -> default capped
      expect((w.get('input[data-test="amount-input"]').element as HTMLInputElement).value).toBe('3')
    })

    it.each([
      ['6', true], // above requested 5 although stock is 9
      ['5.01', true],
      ['5', false],
      ['2', false], // partial pick stays valid
    ])('caps amount %s at the requested 5 (blocked: %s)', async (value, blocked) => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      await scan(w, 'B-2', { found: false })
      await w.get('input[data-test="amount-input"]').setValue(value)
      await flushPromises()
      const disabled = w.get('[data-test="confirm-bulk"]').attributes('disabled') !== undefined
      expect(disabled).toBe(blocked)
      expect(w.find('[data-test="amount-error"]').exists()).toBe(blocked)
    })

    it.each([['0'], ['4'], ['-1']])('validates amount %s against stock 3', async (value) => {
      const w = await mountIt(candidates())
      await scan(w, 'PRODUCT', productScan)
      await scan(w, 'A-1', { found: false })
      await w.get('input[data-test="amount-input"]').setValue(value)
      await flushPromises()
      expect(w.get('[data-test="confirm-bulk"]').attributes('disabled')).toBeDefined()
      expect(w.find('[data-test="amount-error"]').exists()).toBe(true)
    })
  })

  describe('custom assign (item not tied to a V row)', () => {
    const synthetic = () => ({ product, amount: '5', unit_of_measure: 'ks' }) as never

    const mountCustom = async (candidates: unknown[], assign: (...a: number[]) => unknown) => {
      infoMock.mockResolvedValue({ data: { data: [{ locations: [{ items: candidates }] }] } })
      const wrapper = mount(MobilePickFlow, {
        props: {
          warehouseOrderCode: 'W1',
          item: synthetic(),
          assign: assign as never,
          show: false,
        },
        global: { stubs },
      })
      await wrapper.setProps({ show: true })
      await flushPromises()
      return wrapper
    }

    it.each([
      ['whole serialized item', stock(1, 3, 'SERIALIZED_PACKAGE', 'A-1'), 3],
      [
        'serialized item bigger than the request is unpacked',
        stock(1, 8, 'SERIALIZED_PACKAGE', 'A-1'),
        5,
      ],
    ])('%s: the callback gets the picked amount, no V row call', async (_name, item, amount) => {
      const assign = vi.fn().mockResolvedValue(null)
      const w = await mountCustom([], assign)
      await scan(w, 'BC-1', asItem(item))
      if (item.amount > 5) await w.get('[data-test="confirm-serialized"]').trigger('click')
      await flushPromises()

      expect(assign).toHaveBeenCalledWith(1, amount)
      expect(assignMock).not.toHaveBeenCalled()
      expect(w.emitted('confirm')).toHaveLength(1)
    })

    it('bulk goods: the callback gets the item and the chosen amount', async () => {
      const assign = vi.fn().mockResolvedValue(null)
      const w = await mountCustom([stock(2, 9, 'FUNGIBLE', 'B-2')], assign)
      await scan(w, 'PRODUCT', { found: true, entity_type: 'product', product })
      await scan(w, 'B-2', { found: false })
      await w.get('input[data-test="amount-input"]').setValue('4')
      await w.get('[data-test="confirm-bulk"]').trigger('click')
      await flushPromises()

      expect(assign).toHaveBeenCalledWith(2, 4)
      expect(assignMock).not.toHaveBeenCalled()
    })

    it('shows the failure message inline and does not confirm', async () => {
      const assign = vi.fn().mockResolvedValue('Na položce je volných jen 1 ks')
      const w = await mountCustom([], assign)
      await scan(w, 'BC-1', asItem(stock(1, 3, 'SERIALIZED_PACKAGE', 'A-1')))

      expect(w.get('[data-test="scan-error"]').text()).toContain('Na položce je volných jen 1 ks')
      expect(w.emitted('confirm')).toBeUndefined()
    })

    it('offers no label printing without a V row', async () => {
      const w = await mountCustom([], vi.fn())
      expect(w.find('[data-test="print-label"]').exists()).toBe(false)
    })
  })
})
