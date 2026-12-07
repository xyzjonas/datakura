import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ printBarcode: vi.fn() }))
vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printBarcode: mocks.printBarcode }),
}))

import PrintItemLabelButton from '../PrintItemLabelButton.vue'

const props = {
  gate: 'issue_note',
  recordCode: 'WOUT-1',
  itemId: 7,
  barcode: 'BC-1',
  text: 'Šroub',
}

describe('PrintItemLabelButton', () => {
  it.each([{ compact: false }, { compact: true }])(
    'prints the gate label of the item on every click (compact: $compact)',
    async ({ compact }) => {
      mocks.printBarcode.mockReset().mockResolvedValue(true)
      const wrapper = mount(PrintItemLabelButton, { props: { ...props, compact } } as never)

      await wrapper.trigger('click')
      await flushPromises()
      await wrapper.trigger('click')
      await flushPromises()

      expect(mocks.printBarcode).toHaveBeenCalledTimes(2)
      expect(mocks.printBarcode).toHaveBeenCalledWith('BC-1', 'Šroub', undefined, {
        gate: 'issue_note',
        recordCode: 'WOUT-1',
        itemId: 7,
      })
    },
  )

  it('prints without a barcode (fungible item) and ignores clicks while in flight', async () => {
    let finish: (v: boolean) => void = () => {}
    mocks.printBarcode.mockReset().mockReturnValue(new Promise((r) => (finish = r)))
    const wrapper = mount(PrintItemLabelButton, {
      props: { ...props, barcode: undefined },
    } as never)

    await wrapper.trigger('click')
    await wrapper.trigger('click')
    expect(mocks.printBarcode).toHaveBeenCalledTimes(1)
    expect(mocks.printBarcode.mock.calls[0]?.[0]).toBe('')

    finish(true)
    await flushPromises()
    await wrapper.trigger('click')
    expect(mocks.printBarcode).toHaveBeenCalledTimes(2)
  })
})
