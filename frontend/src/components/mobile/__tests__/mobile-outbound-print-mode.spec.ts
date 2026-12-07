import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderSchema } from '@/client'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ printBarcode: vi.fn() }))
vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printBarcode: mocks.printBarcode }),
}))

import MobileOutboundPrintMode from '../MobileOutboundPrintMode.vue'
import ScanInput from '../ScanInput.vue'

const item = (id: number, pending: boolean, barcode: string | null) => ({
  id,
  pending,
  item_barcode: barcode,
  product: { name: `Produkt ${id}`, code: `P${id}` },
})

const order = {
  code: 'WOUT-1',
  order_items: [item(1, false, 'BC-1'), item(2, true, 'BC-2'), item(3, false, null)],
} as unknown as OutboundWarehouseOrderSchema

const mountIt = () =>
  mount(MobileOutboundPrintMode, {
    props: { order, show: true },
    global: {
      stubs: {
        MobileFlowDialog: { template: '<div><slot /></div>' },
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
  beforeEach(() => mocks.printBarcode.mockReset().mockResolvedValue(true))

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
})
