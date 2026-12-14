import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { normalizeTable, type InspectionTable } from '../inspection-table'
import InspectionStatusBadge from '../InspectionStatusBadge.vue'
import ManufacturingInspectionTable from '../ManufacturingInspectionTable.vue'

installQuasarPlugin()

const mountTable = (modelValue: InspectionTable) => {
  const wrapper = mount(ManufacturingInspectionTable, {
    props: {
      modelValue,
      // mutate in place so that the (non-reactive) test model reflects the changes
      'onUpdate:modelValue': (v: InspectionTable) => wrapper.setProps({ modelValue: v }),
    },
    global: { stubs: { ConfirmDialog: true } },
  })
  return wrapper
}

describe('ManufacturingInspectionTable', () => {
  it('adds columns and rows keeping every row as wide as the header', async () => {
    const model: InspectionTable = { columns: ['A'], rows: [['1']] }
    const wrapper = mountTable(model)

    await wrapper.find('[data-test="add-column"]').trigger('click')
    await wrapper.find('[data-test="add-row"]').trigger('click')

    expect(model.columns).toEqual(['A', ''])
    expect(model.rows).toEqual([
      ['1', null],
      [null, null],
    ])
    expect(wrapper.findAll('[data-test="cell"]')).toHaveLength(4)
  })

  it('removes an empty column and a row without asking', async () => {
    const model: InspectionTable = {
      columns: ['A', 'B'],
      rows: [
        ['1', null],
        ['2', null],
      ],
    }
    const wrapper = mountTable(model)

    await wrapper.findAll('[data-test="remove-column"]')[1]!.trigger('click')
    await wrapper.findAll('[data-test="remove-row"]')[0]!.trigger('click')

    expect(model).toEqual({ columns: ['A'], rows: [['2']] })
  })

  it('keeps a column holding data until confirmed', async () => {
    const model: InspectionTable = { columns: ['A', 'B'], rows: [['1', '2']] }
    const wrapper = mountTable(model)

    await wrapper.findAll('[data-test="remove-column"]')[1]!.trigger('click')

    expect(model.columns).toEqual(['A', 'B'])
  })
})

describe('normalizeTable', () => {
  it('turns empty inputs into null and keeps zero', () => {
    const table = { columns: ['A', 'B', 'C'], rows: [['', '0', '1.5']] }
    expect(normalizeTable(table).rows).toEqual([[null, '0', '1.5']])
  })
})

describe('InspectionStatusBadge', () => {
  it.each([
    ['pending', 'Kontrola čeká'],
    ['in_progress', 'Kontrola probíhá'],
    ['completed', 'Kontrola hotová'],
  ] as const)('renders %s', (status, label) => {
    const wrapper = mount(InspectionStatusBadge, { props: { status } })
    expect(wrapper.text()).toBe(label)
  })
})

describe('ManufacturingInspectionTable text cells', () => {
  it('renders cells as text inputs accepting any text', async () => {
    const model: InspectionTable = { columns: ['A'], rows: [['1.50'], ['OK']] }
    const wrapper = mountTable(model)
    const inputs = wrapper.findAll('[data-test="cell"]')

    expect(inputs.map((i) => i.attributes('type'))).toEqual(['text', 'text'])
    expect(inputs.map((i) => (i.element as HTMLInputElement).value)).toEqual(['1.50', 'OK'])

    await inputs[1]!.setValue('NOK / Ø 12,5')
    expect(model.rows[1]).toEqual(['NOK / Ø 12,5'])
  })
})

describe('ManufacturingInspectionTable validation', () => {
  it('flags only blank column names as invalid', () => {
    const wrapper = mountTable({ columns: ['A', ' ', ''], rows: [] })

    expect(wrapper.findAll('.q-field--error')).toHaveLength(2)
  })
})
