import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderSchema } from '@/client'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ printBarcode: vi.fn(), beep: vi.fn() }))
vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printBarcode: mocks.printBarcode }),
}))
vi.mock('@/composables/use-beep', () => ({ useBeep: () => ({ beep: mocks.beep }) }))

import MobileLabelPrintMode from '../MobileLabelPrintMode.vue'

const item = (id: number, pending: boolean, barcode: string | null) => ({
  id,
  pending,
  product: { name: `Produkt ${id}`, code: `P${id}` },
  warehouse_item: barcode === null ? null : { primary_barcode: barcode },
})

const order = {
  code: 'WOUT-1',
  order_items: [item(1, false, 'ABC123'), item(2, true, 'PENDING1'), item(3, false, null)],
} as unknown as OutboundWarehouseOrderSchema

const wrappers: ReturnType<typeof mount>[] = []
const mountIt = () => {
  const w = mount(MobileLabelPrintMode, { props: { order }, attachTo: document.body })
  wrappers.push(w)
  return w
}

const scan = async (w: ReturnType<typeof mountIt>, code: string) => {
  const input = w.get('input')
  await input.setValue(code)
  await input.trigger('keydown.enter')
  await flushPromises()
}

describe('MobileLabelPrintMode', () => {
  afterEach(() => wrappers.splice(0).forEach((w) => w.unmount()))

  beforeEach(() => {
    vi.clearAllMocks()
    mocks.printBarcode.mockResolvedValue(true)
  })

  it('prints a label of a picked item with the issue note gate and beeps twice', async () => {
    const w = mountIt()
    await scan(w, 'ABC123')
    expect(mocks.printBarcode).toHaveBeenCalledWith('ABC123', 'Produkt 1', undefined, {
      gate: 'issue_note',
      recordCode: 'WOUT-1',
      itemId: 1,
    })
    expect(mocks.beep.mock.calls).toEqual([['ok'], ['ok']])
    expect(w.get('[data-test="printed-count"]').text()).toBe('1')
    expect(w.get('[data-test="last-printed"]').text()).toBe('Produkt 1')
  })

  it('prints the same barcode repeatedly and matches case-insensitively', async () => {
    const w = mountIt()
    await scan(w, 'abc123')
    await scan(w, ' ABC123 ')
    expect(mocks.printBarcode).toHaveBeenCalledTimes(2)
    expect(w.get('[data-test="printed-count"]').text()).toBe('2')
  })

  it.each([
    { name: 'unknown barcode', code: 'NOPE' },
    { name: 'barcode of a pending (not picked) item', code: 'PENDING1' },
  ])('rejects $name: error beep, message, nothing printed', async ({ code }) => {
    const w = mountIt()
    await scan(w, code)
    expect(mocks.printBarcode).not.toHaveBeenCalled()
    expect(mocks.beep.mock.calls).toEqual([['error']])
    expect(w.get('[data-test="scan-error"]').text()).toContain(code)
    expect(w.get('[data-test="printed-count"]').text()).toBe('0')
  })

  it.each([
    {
      name: 'printing is cancelled / refused',
      setup: () => mocks.printBarcode.mockResolvedValue(false),
    },
    {
      name: 'the request throws',
      setup: () => mocks.printBarcode.mockRejectedValue(new Error('x')),
    },
  ])('signals an error when $name and stays usable', async ({ setup }) => {
    setup()
    const w = mountIt()
    await scan(w, 'ABC123')
    expect(mocks.beep).toHaveBeenLastCalledWith('error')
    expect(w.find('[data-test="scan-error"]').exists()).toBe(true)
    expect(w.get('[data-test="printed-count"]').text()).toBe('0')

    mocks.printBarcode.mockResolvedValue(true)
    await scan(w, 'ABC123')
    expect(w.get('[data-test="printed-count"]').text()).toBe('1')
  })

  it('keeps the scan input focused after a scan', async () => {
    const w = mountIt()
    await scan(w, 'ABC123')
    await flushPromises()
    expect(document.activeElement).toBe(w.get('input').element)
  })

  it('emits close', async () => {
    const w = mountIt()
    await w.get('[data-test="print-mode-close"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)
  })
})
