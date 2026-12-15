import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { LabelCatalogSchema } from '@/client'
import LabelEditor from '../LabelEditor.vue'
import type { LabelLayout } from '../types'

const CATALOG: LabelCatalogSchema = { fields: [{ key: 'product_name', label: 'Název' }] }

const layout = (count: number): LabelLayout => ({
  page: {
    width_mm: 100,
    height_mm: 50,
    dpi: 203,
    margin_mm: 3,
    valign: 'between',
    barcode_height_mm: 12,
  },
  sections: Array.from({ length: count }, (_, i) => ({
    columns: [[{ text: `s${i}` }]],
    align: 'center' as const,
  })),
})

const mountEditor = (count: number) => {
  const wrapper = mount(LabelEditor, {
    props: {
      modelValue: layout(count),
      catalog: CATALOG,
      'onUpdate:modelValue': (value: LabelLayout) => wrapper.setProps({ modelValue: value }),
    },
    global: {
      stubs: {
        LayoutBlock: { props: ['title'], template: '<div class="block"><slot /></div>' },
        LabelSectionRow: { props: ['modelValue'], template: '<div class="row" />' },
        LabelPageEditor: true,
        ListRow: {
          props: ['index', 'count'],
          emits: ['move', 'remove'],
          template:
            '<div class="list-row"><button class="up" @click="$emit(\'move\', -1)" /><button class="down" @click="$emit(\'move\', 1)" /><button class="rm" @click="$emit(\'remove\')" /><slot /></div>',
        },
        QBtn: {
          emits: ['click'],
          template: '<button @click="$emit(\'click\')" />',
        },
      },
    },
  })
  return wrapper
}

const texts = (wrapper: ReturnType<typeof mountEditor>) =>
  (wrapper.props('modelValue') as LabelLayout).sections.map((s) => s.columns[0]![0]!.text)

describe('LabelEditor', () => {
  it('renders one block per section', () => {
    expect(mountEditor(3).findAll('.row')).toHaveLength(3)
  })

  it('says so when the label has no section', () => {
    expect(mountEditor(0).text()).toContain('Štítek je prázdný')
  })

  it('appends a centered single column section', async () => {
    const wrapper = mountEditor(1)

    await wrapper.find('[data-test="add-section"]').trigger('click')

    const sections = (wrapper.props('modelValue') as LabelLayout).sections
    expect(sections).toHaveLength(2)
    expect(sections[1]).toEqual({ columns: [[]], align: 'center' })
  })

  it('stops offering sections at the limit of the API', () => {
    const wrapper = mountEditor(10)

    expect(wrapper.find('[data-test="add-section"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('nelze')
  })

  it('moves a section down and up', async () => {
    const wrapper = mountEditor(3)

    await wrapper.findAll('.down')[0]!.trigger('click')
    expect(texts(wrapper)).toEqual(['s1', 's0', 's2'])

    await wrapper.findAll('.up')[2]!.trigger('click')
    expect(texts(wrapper)).toEqual(['s1', 's2', 's0'])
  })

  it('removes a section', async () => {
    const wrapper = mountEditor(3)

    await wrapper.findAll('.rm')[1]!.trigger('click')

    expect(texts(wrapper)).toEqual(['s0', 's2'])
  })
})
