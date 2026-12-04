import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type {
  InboundWarehouseOrderItemSchema,
  OutboundWarehouseOrderItemSchema,
  WarehouseItemSchema,
} from '@/client'
import InboundWarehouseItemEditableRow from '../InboundWarehouseItemEditableRow.vue'
import OutboundWarehouseOrderItemRow from '../OutboundWarehouseOrderItemRow.vue'

installQuasarPlugin()

const stubs = {
  RouterLink: { template: '<a><slot /></a>' },
  PrintBarcodeButton: { template: '<button data-test="print-label" />' },
  OutboundWarehousePickDialog: true,
  OffloadItemToChildOrderDialog: true,
  InboundWarehouseOrderTrackDialog: true,
  InboundWarehouseOrderRemoveItemDialog: true,
  LocationSelectionDialog: true,
  ProductCustomsWeightDialog: true,
  ConfirmDialog: true,
  WarehouseItemAmountBadge: true,
  WarehouseItemTypeBadgeGroup: true,
  WarehouseItemLink: true,
  CountryBadge: true,
  IndexRectangle: true,
}

const product = { name: 'Matice', code: 'P1', unit: 'ks' }

describe.each([
  ['pending', true, null, false],
  ['picked without barcode', false, null, false],
  ['picked with barcode', false, 'BC-1', true],
  ['pending with barcode', true, 'BC-1', false],
])('OutboundWarehouseOrderItemRow print button - %s', (_n, pending, barcode, visible) => {
  it(`visible = ${visible}`, () => {
    const item = {
      id: 1,
      amount: '1',
      unit_of_measure: 'ks',
      pending,
      product,
      warehouse_item: { id: 5, primary_barcode: barcode, location: null },
    } as unknown as OutboundWarehouseOrderItemSchema
    const w = mount(OutboundWarehouseOrderItemRow, {
      props: { index: 0, item, warehouseOrderCode: 'W1' },
      global: { stubs },
    })
    expect(w.find('[data-test="print-label"]').exists()).toBe(visible)
  })
})

describe.each([
  ['barcode present', [{ id: 5, primary_barcode: 'BC-1' }], 5, true],
  ['warehouse item without barcode', [{ id: 5, primary_barcode: null }], 5, false],
  ['item not materialised yet', [], null, false],
  ['other warehouse item', [{ id: 6, primary_barcode: 'BC-9' }], 5, false],
])('InboundWarehouseItemEditableRow print button - %s', (_n, warehouseItems, wid, visible) => {
  it(`visible = ${visible}`, () => {
    const item = {
      id: 1,
      amount: '1',
      unit_of_measure: 'ks',
      pending: true,
      product,
      tracking_level: 'FUNGIBLE',
      warehouse_item_id: wid,
    } as unknown as InboundWarehouseOrderItemSchema
    const w = mount(InboundWarehouseItemEditableRow, {
      props: {
        index: 0,
        item,
        warehouseItems: warehouseItems as unknown as WarehouseItemSchema[],
        readonly: true,
      },
      global: { stubs },
    })
    expect(w.find('[data-test="print-label"]').exists()).toBe(visible)
  })
})
