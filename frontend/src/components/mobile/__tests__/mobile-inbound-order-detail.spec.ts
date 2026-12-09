import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { InboundWarehouseOrderSchema } from '@/client'
import MobileInboundOrderDetail from '../MobileInboundOrderDetail.vue'

installQuasarPlugin()
// unmount so ScanInput timers never outlive the jsdom environment
enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({
  transition: vi.fn(),
  notify: vi.fn(),
  lookup: vi.fn(),
  printBarcodes: vi.fn(),
  printBarcode: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseTransitionInboundWarehouseOrder: mocks.transition,
  warehouseApiRoutesWarehousePutawayInboundWarehouseOrderItem: vi.fn(),
  warehouseApiRoutesProductGetProductWarehouseInfo: vi
    .fn()
    .mockResolvedValue({ ok: true, data: { data: [] } }),
  warehouseApiRoutesWarehouseGetWarehouseLocations: vi
    .fn()
    .mockResolvedValue({ ok: true, data: { data: [] } }),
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
vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printBarcodes: mocks.printBarcodes, printBarcode: mocks.printBarcode }),
}))
vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

const product = (code: string) => ({ code, name: `Produkt ${code}` })

const makeOrder = (state = 'pending'): InboundWarehouseOrderSchema =>
  ({
    code: 'PR1',
    state,
    created: '2026-01-01T10:00:00Z',
    remaining_amount: 2,
    total_amount: 3,
    order: {
      code: 'OBJ1',
      type: 'Inbound',
      supplier: { name: 'Dodavatel s.r.o.' },
      customer: { name: 'X' },
    },
    order_items: [
      {
        id: 1,
        product: product('A'),
        unit_of_measure: 'KS',
        amount: '1',
        tracking_level: 'SERIALIZED_PACKAGE',
        pending: true,
        warehouse_item_id: 11,
      },
      {
        id: 2,
        product: product('A'),
        unit_of_measure: 'KS',
        amount: '1',
        tracking_level: 'SERIALIZED_PACKAGE',
        pending: true,
        warehouse_item_id: 12,
      },
      {
        id: 3,
        product: product('B'),
        unit_of_measure: 'KS',
        amount: '5',
        tracking_level: 'FUNGIBLE',
        pending: false,
        warehouse_item_id: 13,
      },
    ],
    items: [
      { id: 11, primary_barcode: 'BC-11', location: { code: 'RECV' } },
      { id: 12, primary_barcode: 'BC-12', location: { code: 'RECV' } },
      { id: 13, primary_barcode: null, location: { code: 'A1' } },
    ],
  }) as unknown as InboundWarehouseOrderSchema

const mountDetail = (order = makeOrder()) =>
  mount(MobileInboundOrderDetail, {
    props: { order },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        ReceivingLocationSelect: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<select data-test="location" :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value || undefined)"><option value=""></option><option value="RECV">RECV</option></select>',
        },
      },
    },
  })

const scan = async (wrapper: ReturnType<typeof mountDetail>, code: string) => {
  const input = wrapper.get('input[data-test="scan-input"]')
  await input.setValue(code)
  await input.trigger('keydown.enter')
  await flushPromises()
}

beforeEach(() => vi.clearAllMocks())

describe('MobileInboundOrderDetail', () => {
  it('shows header info and progress', () => {
    const wrapper = mountDetail()
    expect(wrapper.text()).toContain('PR1')
    expect(wrapper.text()).toContain('Dodavatel s.r.o.')
    expect(wrapper.text()).toContain('OBJ1')
    expect(wrapper.get('[data-test="order-progress"]').text()).toBe('Zbývá 2 / 3')
  })

  it('groups items by stock product', () => {
    const wrapper = mountDetail()
    const groups = wrapper.findAll('[data-test="product-group"]')
    expect(groups).toHaveLength(2)
    expect(groups[0].text()).toContain('Produkt A')
    expect(groups[0].text()).toContain('2×')
    expect(groups[0].text()).toContain('2 k naskladnění')
    expect(groups[1].text()).toContain('1 hotovo')
  })

  it.each([
    { itemsPending: false, hidden: 'filter-done', label: 'Žádné položky k naskladnění' },
    { itemsPending: true, hidden: 'filter-pending', label: 'Žádné hotové položky' },
    { itemsPending: true, hidden: null, label: 'Žádné položky' },
  ])('labels the empty bucket ($label)', async ({ itemsPending, hidden, label }) => {
    const order = makeOrder()
    // all items in one bucket; hide that bucket so the empty one is shown (null: hide both)
    order.order_items = order.order_items.map((i) => ({ ...i, pending: itemsPending }))
    const wrapper = mountDetail(order)
    if (hidden) await wrapper.get(`[data-test="${hidden}"]`).trigger('click')
    else await wrapper.get('[data-test="filter-pending"]').trigger('click')
    if (!hidden) await wrapper.get('[data-test="filter-done"]').trigger('click')
    expect(wrapper.get('[data-test="empty-label"]').text()).toBe(label)
  })

  it('keeps the generic label for an order without items', () => {
    const order = makeOrder()
    order.order_items = []
    expect(mountDetail(order).get('[data-test="empty-label"]').text()).toBe('Žádné položky')
  })

  it('bulk prints every label of the product group', async () => {
    const wrapper = mountDetail()
    const button = wrapper.get('[data-test="group-print-all"]')
    expect(button.text()).toContain('(2)')

    await button.trigger('click')
    await flushPromises()

    // every label is printed at the goods receipt gate, over its own order item
    const context = (itemId: number) => ({ gate: 'goods_receipt', recordCode: 'PR1', itemId })
    expect(mocks.printBarcodes).toHaveBeenCalledWith([
      { barcode: 'BC-11', text: 'Produkt A', context: context(1) },
      { barcode: 'BC-12', text: 'Produkt A', context: context(2) },
    ])
  })

  it.each([
    { type: 'Inbound', gate: 'goods_receipt' },
    { type: 'Manufacturing', gate: 'production_receipt' },
  ])('prints labels of a $type order at the $gate gate', async ({ type, gate }) => {
    const order = makeOrder()
    order.order.type = type as InboundWarehouseOrderSchema['order']['type']
    const wrapper = mountDetail(order)

    await wrapper.get('[data-test="group-print-all"]').trigger('click')
    await flushPromises()

    const [labels] = mocks.printBarcodes.mock.calls[0]
    expect(labels.map((l: { context: { gate: string } }) => l.context.gate)).toEqual([gate, gate])
  })

  it('hides the pending groups with the filter', async () => {
    const wrapper = mountDetail()
    await wrapper.get('[data-test="filter-pending"]').trigger('click')
    const groups = wrapper.findAll('[data-test="product-group"]')
    expect(groups).toHaveLength(1)
    expect(groups[0].text()).toContain('Produkt B')
  })

  it('opens the putaway flow for a scanned item of this order', async () => {
    mocks.lookup.mockResolvedValue({
      found: true,
      entity_type: 'warehouse_item',
      warehouse_item: { id: 12 },
    })
    const wrapper = mountDetail()

    await scan(wrapper, 'BC-12')

    expect(wrapper.find('[data-test="putaway-item"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="scan-error"]').exists()).toBe(false)
  })

  it('opens the putaway flow for a scanned product barcode', async () => {
    mocks.lookup.mockResolvedValue({ found: true, entity_type: 'product', product: { code: 'A' } })
    const wrapper = mountDetail()

    await scan(wrapper, 'PROD-A')

    expect(wrapper.find('[data-test="putaway-item"]').exists()).toBe(true)
  })

  it.each([
    ['unknown code', { found: false }, 'nebyl nalezen'],
    [
      'item of another order',
      { found: true, entity_type: 'warehouse_item', warehouse_item: { id: 999 } },
      'není na této příjemce',
    ],
    [
      'product not in the order',
      { found: true, entity_type: 'product', product: { code: 'ZZZ' } },
      'není na této příjemce',
    ],
    [
      'already put away item',
      { found: true, entity_type: 'warehouse_item', warehouse_item: { id: 13 } },
      'už naskladněná',
    ],
    [
      'location barcode',
      { found: true, entity_type: 'location', location: { code: 'A1' } },
      'Naskenujte',
    ],
  ])('reports an error for %s', async (_name, result, message) => {
    mocks.lookup.mockResolvedValue(result)
    const wrapper = mountDetail()

    await scan(wrapper, 'X')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain(message)
    expect(wrapper.find('[data-test="putaway-item"]').exists()).toBe(false)
  })

  it('is read-only (office banner, no scan) in state draft', () => {
    const wrapper = mountDetail(makeOrder('draft'))
    expect(wrapper.find('[data-test="readonly-banner"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="arrival-btn"]').exists()).toBe(false)
    expect(wrapper.find('input[data-test="scan-input"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="item-putaway"]').exists()).toBe(false)
  })

  it.each(['pending', 'started', 'draft', 'completed'])(
    'has no arrival button in state %s',
    (state) => {
      expect(mountDetail(makeOrder(state)).find('[data-test="arrival-btn"]').exists()).toBe(false)
    },
  )

  describe('in transit', () => {
    const confirmBtn = (wrapper: ReturnType<typeof mountDetail>) =>
      wrapper.findAll('button').find((b) => b.text() === 'potvrdit')!

    it('offers arrival confirmation instead of the banner, without scanning', () => {
      const wrapper = mountDetail(makeOrder('in transit'))
      expect(wrapper.find('[data-test="arrival-btn"]').exists()).toBe(true)
      expect(wrapper.find('[data-test="readonly-banner"]').exists()).toBe(false)
      expect(wrapper.find('input[data-test="scan-input"]').exists()).toBe(false)
    })

    it('disables confirm until a location is chosen', async () => {
      const wrapper = mountDetail(makeOrder('in transit'))
      expect(confirmBtn(wrapper).attributes('disabled')).toBeDefined()

      await wrapper.get('[data-test="location"]').setValue('RECV')
      expect(confirmBtn(wrapper).attributes('disabled')).toBeUndefined()
    })

    it('confirms arrival with the chosen location and updates the order', async () => {
      mocks.transition.mockResolvedValue({ ok: true, data: { data: makeOrder('draft') } })
      const wrapper = mountDetail(makeOrder('in transit'))

      await wrapper.get('[data-test="location"]').setValue('RECV')
      await confirmBtn(wrapper).trigger('click')
      await flushPromises()

      expect(mocks.transition).toHaveBeenCalledWith({
        path: { code: 'PR1' },
        body: { location_code: 'RECV' },
      })
      expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
      expect(wrapper.emitted('update:order')?.[0][0]).toMatchObject({ state: 'draft' })
    })

    it('keeps the order unchanged when the transition fails', async () => {
      mocks.transition.mockResolvedValue({ ok: false })
      const wrapper = mountDetail(makeOrder('in transit'))

      await wrapper.get('[data-test="location"]').setValue('RECV')
      await confirmBtn(wrapper).trigger('click')
      await flushPromises()

      expect(mocks.notify).not.toHaveBeenCalled()
      expect(wrapper.emitted('update:order')).toBeUndefined()
      expect(wrapper.find('[data-test="arrival-btn"]').exists()).toBe(true)
    })
  })
})
