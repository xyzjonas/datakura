import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { OutboundWarehouseOrderItemSchema } from '@/client'
import OutboundWarehouseOrderItemRow from '../OutboundWarehouseOrderItemRow.vue'

installQuasarPlugin()

const mountIt = (pending: boolean) =>
  mount(OutboundWarehouseOrderItemRow, {
    props: {
      index: 0,
      warehouseOrderCode: 'W1',
      item: {
        id: 1,
        amount: '2',
        unit_of_measure: 'ks',
        pending,
        index: 0,
        item_barcode: null, // fungible item without a barcode still gets a label
        product: { name: 'Matice', code: 'P1' },
        desired_package_type_name: null,
        desired_batch_code: null,
        required_origin_country: null,
      } as unknown as OutboundWarehouseOrderItemSchema,
    },
    global: {
      stubs: {
        RouterLink: { template: '<a><slot /></a>' },
        OutboundWarehousePickDialog: true,
        OffloadItemToChildOrderDialog: true,
        PrintItemLabelButton: { template: '<button data-test="print-label" />' },
        WarehouseItemAmountBadge: true,
        CountryBadge: true,
        IndexRectangle: true,
      },
    },
  })

describe('OutboundWarehouseOrderItemRow - label printing', () => {
  it.each([
    { pending: false, visible: true },
    { pending: true, visible: false },
  ])('print button visible=$visible for pending=$pending', ({ pending, visible }) => {
    expect(mountIt(pending).find('[data-test="print-label"]').exists()).toBe(visible)
  })
})
