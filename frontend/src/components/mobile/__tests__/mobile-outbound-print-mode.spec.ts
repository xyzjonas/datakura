import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderSchema } from '@/client'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ printBarcode: vi.fn(), printBarcodes: vi.fn() }))
vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printBarcode: mocks.printBarcode, printBarcodes: mocks.printBarcodes }),
}))

import MobileOutboundPrintMode from '../MobileOutboundPrintMode.vue'
import ScanInput from '../ScanInput.vue'

const item = (id: number, pending: boolean, barcode: string | null, unavailable = false) => ({
  id,
  pending,
  unavailable,
  item_barcode: barcode,
  product: { name: `Produkt ${id}`, code: `P${id}` },
})

const orderOf = (items: ReturnType<typeof item>[]) =>
  ({ code: 'WOUT-1', order_items: items }) as unknown as OutboundWarehouseOrderSchema

const order = orderOf([item(1, false, 'BC-1'), item(2, true, 'BC-2'), item(3, false, null)])

const mountIt = (o = order) =>
  mount(MobileOutboundPrintMode, {
    props: { order: o, show: true },
    global: {
      stubs: {
        MobileFlowDialog: { template: '<div><slot /></div>' },
        QBtn: {
          props: ['disable', 'label'],
          emits: ['click'],
          template: '<button :disabled="disable" @click="$emit(\'click\')">{{ label }}</button>',
        },
        ScanInput: {
          props: ['error'],
          emits: ['scan', 'update:error'],
          template: '<div data-test="scan" :data-error="error" />',
        },
      },
    },
  })

const scan = async (wrapper: ReturnType<typeof mountIt>, code: string) => {
  wrapper.findComponent(ScanInput).vm.$emit('scan', code)
  await flushPromises()
}

describe('MobileOutboundPrintMode', () => {
  beforeEach(() => {
    mocks.printBarcode.mockReset().mockResolvedValue(true)
    mocks.printBarcodes.mockReset().mockImplementation(async (l: unknown[]) => l.length)
  })

  it('prints the issue note label of the scanned picked item, repeatedly', async () => {
    const wrapper = mountIt()
    await scan(wrapper, 'BC-1')
    await scan(wrapper, 'BC-1')

    expect(mocks.printBarcode).toHaveBeenCalledTimes(2)
    expect(mocks.printBarcode).toHaveBeenCalledWith('BC-1', 'Produkt 1', undefined, {
      gate: 'issue_note',
      recordCode: 'WOUT-1',
      itemId: 1,
    })
    expect(wrapper.get('[data-test="last-printed"]').text()).toContain('2×')
  })

  it.each([
    ['unknown barcode', 'NOPE'],
    ['pending item', 'BC-2'],
  ])('rejects a scan of %s without printing', async (_, code) => {
    const wrapper = mountIt()
    await scan(wrapper, code)

    expect(mocks.printBarcode).not.toHaveBeenCalled()
    expect(wrapper.get('[data-test="scan"]').attributes('data-error')).toContain(code)
    expect(wrapper.find('[data-test="last-printed"]').exists()).toBe(false)
  })

  it('does not count a failed print', async () => {
    mocks.printBarcode.mockResolvedValue(false)
    const wrapper = mountIt()
    await scan(wrapper, 'BC-1')

    expect(wrapper.find('[data-test="last-printed"]').exists()).toBe(false)
  })

  describe('print all', () => {
    const gate = (id: number) => ({ gate: 'issue_note', recordCode: 'WOUT-1', itemId: id })

    it.each([
      ['all available rows incl. pending', [item(1, false, 'A'), item(2, true, 'B')], [1, 2]],
      ['skips unavailable rows', [item(1, false, 'A'), item(2, false, 'B', true)], [1]],
      ['skips rows without barcode', [item(1, false, null), item(2, false, 'B')], [2]],
    ])('sends one batch: %s', async (_, items, ids) => {
      const wrapper = mountIt(orderOf(items))
      await wrapper.get('[data-test="print-all"]').trigger('click')
      await flushPromises()

      expect(mocks.printBarcodes).toHaveBeenCalledTimes(1)
      expect(mocks.printBarcodes).toHaveBeenCalledWith(
        ids.map((id) => ({
          barcode: items.find((i) => i.id === id)!.item_barcode,
          text: `Produkt ${id}`,
          context: gate(id),
        })),
      )
      expect(wrapper.get('[data-test="print-all"]').text()).toContain(`(${ids.length})`)
    })

    it.each([
      ['no rows', []],
      ['only unavailable / barcode-less rows', [item(1, false, 'A', true), item(2, false, null)]],
    ])('is disabled with %s', async (_, items) => {
      const wrapper = mountIt(orderOf(items))
      const btn = wrapper.get('[data-test="print-all"]')
      expect(btn.attributes('disabled')).toBeDefined()
      await btn.trigger('click')
      expect(mocks.printBarcodes).not.toHaveBeenCalled()
    })

    it('reports a partially failed batch without crashing', async () => {
      mocks.printBarcodes.mockResolvedValue(1)
      const wrapper = mountIt(orderOf([item(1, false, 'A'), item(2, false, 'B')]))
      await wrapper.get('[data-test="print-all"]').trigger('click')
      await flushPromises()

      expect(wrapper.get('[data-test="scan"]').attributes('data-error')).toContain('1 z 2')
    })
  })
})
