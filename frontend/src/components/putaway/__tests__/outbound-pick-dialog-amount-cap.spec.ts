import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { OutboundWarehouseOrderItemSchema } from '@/client'

installQuasarPlugin()

const lookupMock = vi.fn()
const infoMock = vi.fn()

vi.mock('@/client', () => ({
  warehouseApiRoutesProductGetProductWarehouseInfo: (...a: unknown[]) => infoMock(...a),
  warehouseApiRoutesWarehouseAssignOutboundWarehouseOrderItem: vi.fn(),
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (r: { data: unknown }) => r.data }),
}))
vi.mock('@/composables/use-app-settings', () => ({
  useAppSettings: () => ({ scannerMode: ref(false) }),
}))
vi.mock('@/composables/use-barcode-lookup', () => ({
  useBarcodeLookup: () => ({ lookup: lookupMock, loading: ref(false), error: ref(null) }),
}))

import OutboundWarehousePickDialog from '../OutboundWarehousePickDialog.vue'

// stock (9) is larger than the requested amount (2)
const stockItem = {
  id: 1,
  amount: 9,
  unit_of_measure: 'ks',
  tracking_level: 'SERIALIZED_PACKAGE',
  product: { name: 'Matice', code: 'P1' },
  location: { code: 'L-1', warehouse_name: 'Sklad' },
  batch: null,
}

const item = {
  id: 1,
  amount: '2',
  product: { name: 'Matice', code: 'P1', unit: 'ks' },
  desired_package_type_name: null,
  desired_batch_code: null,
  required_origin_country: null,
} as unknown as OutboundWarehouseOrderItemSchema

const stubs = {
  QDialog: { template: '<div><slot /></div>' },
  QCard: { template: '<div><slot /></div>' },
  QInnerLoading: true,
  PackageTypeBadge: true,
  BatchBadge: true,
  CountryBadge: true,
  WarehouseItemAmountBadge: true,
  WarehouseItemTypeBadgeGroup: true,
}

const mountScanned = async () => {
  infoMock.mockResolvedValue({ data: { data: [{ locations: [{ items: [stockItem] }] }] } })
  lookupMock.mockResolvedValue({
    found: true,
    entity_type: 'warehouse_item',
    warehouse_item: stockItem,
  })
  const wrapper = mount(OutboundWarehousePickDialog, {
    props: { warehouseOrderCode: 'W1', item, show: false },
    global: { stubs },
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('Naskenovat'))!
    .trigger('click')
  await wrapper.get('input').setValue('ABC123')
  await flushPromises()
  return wrapper
}

describe('OutboundWarehousePickDialog - amount capped by requested', () => {
  beforeEach(() => vi.clearAllMocks())

  it.each([
    ['3', true], // above requested 2, below stock 9
    ['2.01', true],
    ['10', true], // above both
    ['2', false],
    ['1', false], // partial pick stays valid
  ])('amount %s blocked=%s', async (value, blocked) => {
    const wrapper = await mountScanned()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Částečně'))!
      .trigger('click')
    await wrapper.get('input[type="number"]').setValue(value)
    await flushPromises()

    const confirm = wrapper.findAll('button').find((b) => b.text().includes('potvrdit výběr'))!
    expect(confirm.attributes('disabled') !== undefined).toBe(blocked)
  })
})
