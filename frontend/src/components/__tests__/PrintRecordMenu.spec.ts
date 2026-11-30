import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import PrintRecordMenu from '@/components/PrintRecordMenu.vue'

const mocks = vi.hoisted(() => ({ printRecord: vi.fn() }))

vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printRecord: mocks.printRecord }),
}))

describe('PrintRecordMenu', () => {
  it('prints the clicked document kind for the record', async () => {
    mocks.printRecord.mockResolvedValue(true)
    const wrapper = mount(PrintRecordMenu, {
      props: {
        recordCode: 'OP-7',
        documents: [
          { target: 'delivery_note', label: 'Dodací list' },
          { target: 'outbound_order', label: 'Objednávka' },
        ],
      },
      global: {
        stubs: {
          QBtnDropdown: { template: '<div><slot /></div>' },
          QList: { template: '<div><slot /></div>' },
          QItem: {
            emits: ['click'],
            template: '<button @click="$emit(\'click\')"><slot /></button>',
          },
          QItemSection: { template: '<span><slot /></span>' },
          QItemLabel: { template: '<span><slot /></span>' },
          QIcon: { template: '<i />' },
        },
      },
    })

    const buttons = wrapper.findAll('button')
    expect(buttons.map((b) => b.text())).toEqual(['Dodací list', 'Objednávka'])

    await buttons[1]!.trigger('click')
    await flushPromises()

    expect(mocks.printRecord).toHaveBeenCalledWith('outbound_order', 'OP-7')
  })
})
