import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderItemSchema } from '@/client'

installQuasarPlugin()

const printBarcode = vi.fn()
const beep = vi.fn()
vi.mock('@/composables/use-print', () => ({ usePrint: () => ({ printBarcode }) }))
vi.mock('@/composables/use-beep', () => ({ useBeep: () => ({ beep }) }))

import MobileLabelPrintMode from '../MobileLabelPrintMode.vue'

const item = (id: number, pending: boolean, barcode: string | null) =>
  ({
    id,
    pending,
    product: { name: `Produkt ${id}`, code: `P${id}` },
    warehouse_item: barcode ? { primary_barcode: barcode } : null,
  }) as unknown as OutboundWarehouseOrderItemSchema

const items = [item(1, false, 'BC-1'), item(2, true, 'BC-2'), item(3, false, null)]

const mountIt = () => mount(MobileLabelPrintMode, { props: { items } })
const scan = async (w: ReturnType<typeof mountIt>, code: string) => {
  await w.get('input[data-test="scan-input"]').setValue(code)
  await w.get('input[data-test="scan-input"]').trigger('keydown.enter')
  await flushPromises()
}

describe('MobileLabelPrintMode', () => {
  beforeEach(() => {
    printBarcode.mockReset().mockResolvedValue(true)
    beep.mockReset()
  })

  it('prints a picked item and beeps twice', async () => {
    const w = mountIt()
    await scan(w, 'BC-1')
    expect(printBarcode).toHaveBeenCalledWith('BC-1', 'Produkt 1')
    expect(beep.mock.calls).toEqual([['ok'], ['ok']])
    expect(w.get('[data-test="last-printed"]').text()).toBe('Produkt 1')
  })

  it('matches case-insensitively and prints repeated scans repeatedly', async () => {
    const w = mountIt()
    await scan(w, 'bc-1')
    await scan(w, 'BC-1')
    expect(printBarcode).toHaveBeenCalledTimes(2)
    expect(w.get('[data-test="print-status"]').text()).toContain('Vytištěno: 2')
  })

  it.each([['UNKNOWN'], ['BC-2' /* still pending */], ['P3' /* no barcode */]])(
    'rejects %s without printing',
    async (code) => {
      const w = mountIt()
      await scan(w, code)
      expect(printBarcode).not.toHaveBeenCalled()
      expect(beep).toHaveBeenCalledWith('error')
      expect(w.get('[data-test="scan-error"]').text()).toContain(code)
    },
  )

  it.each([
    ['cancelled / failed', () => printBarcode.mockResolvedValue(false)],
    ['throwing', () => printBarcode.mockRejectedValue(new Error('boom'))],
  ])('shows an error when printing is %s', async (_n, setup) => {
    setup()
    const w = mountIt()
    await scan(w, 'BC-1')
    expect(beep.mock.calls.at(-1)).toEqual(['error'])
    expect(w.find('[data-test="scan-error"]').exists()).toBe(true)
    expect(w.get('[data-test="print-status"]').text()).toContain('Vytištěno: 0')
  })

  it('emits close', async () => {
    const w = mountIt()
    await w.get('[data-test="close-print-mode"]').trigger('click')
    expect(w.emitted('update:show')?.[0]).toEqual([false])
  })
})
