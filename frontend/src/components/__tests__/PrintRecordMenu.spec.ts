import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import PrintRecordMenu from '@/components/PrintRecordMenu.vue'

const mocks = vi.hoisted(() => ({ printRecord: vi.fn(), openRecordPdf: vi.fn() }))

vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printRecord: mocks.printRecord, openRecordPdf: mocks.openRecordPdf }),
}))

const stubs = {
  QBtnDropdown: { template: '<div><slot /></div>' },
  QList: { template: '<div><slot /></div>' },
  QItem: {
    emits: ['click'],
    template: '<button @click="$emit(\'click\')"><slot /></button>',
  },
  QItemSection: { template: '<span><slot /></span>' },
  QItemLabel: { template: '<span><slot /></span>' },
  QIcon: { template: '<i />' },
}

describe('PrintRecordMenu', () => {
  it('offers PDF and print per document and runs the clicked one', async () => {
    mocks.printRecord.mockResolvedValue(true)
    mocks.openRecordPdf.mockResolvedValue(true)
    const wrapper = mount(PrintRecordMenu, {
      props: {
        recordCode: 'OP-7',
        documents: [
          { target: 'delivery_note', label: 'Dodací list' },
          { target: 'outbound_order', label: 'Objednávka' },
        ],
      },
      global: { stubs },
    })

    const buttons = wrapper.findAll('button')
    expect(buttons.map((b) => b.text())).toEqual([
      'Dodací list - PDF',
      'Dodací list - tisk',
      'Objednávka - PDF',
      'Objednávka - tisk',
    ])

    await buttons[3]!.trigger('click')
    await buttons[0]!.trigger('click')
    await flushPromises()

    expect(mocks.printRecord).toHaveBeenCalledWith('outbound_order', 'OP-7')
    expect(mocks.openRecordPdf).toHaveBeenCalledWith('delivery_note', 'OP-7')
  })

  it('uses the per-document record code over the menu one', async () => {
    mocks.openRecordPdf.mockResolvedValue(true)
    const wrapper = mount(PrintRecordMenu, {
      props: {
        recordCode: 'OP-7',
        documents: [
          { target: 'delivery_note', label: 'Dodací list' },
          { target: 'issue_note', label: 'Výdejka V-1', recordCode: 'V-1' },
          { target: 'issue_note', label: 'Výdejka V-2', recordCode: 'V-2' },
        ],
      },
      global: { stubs },
    })

    await wrapper.findAll('button')[4]!.trigger('click')
    await flushPromises()

    expect(mocks.openRecordPdf).toHaveBeenCalledWith('issue_note', 'V-2')
  })

  it('renders no items without documents', () => {
    const wrapper = mount(PrintRecordMenu, {
      props: { recordCode: 'OP-7', documents: [] },
      global: { stubs },
    })

    expect(wrapper.findAll('button')).toHaveLength(0)
  })
})
