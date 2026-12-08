import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import LabelColumnsEditor from '../LabelColumnsEditor.vue'

const OPTIONS: CatalogFieldSchema[] = [{ key: 'product_name', label: 'Název' }]
const LEFT: LayoutFieldSchema[] = [{ text: 'left' }]
const RIGHT: LayoutFieldSchema[] = [{ text: 'right' }]

const mountEditor = (columns: boolean, right: LayoutFieldSchema[] = []) => {
  const wrapper = mount(LabelColumnsEditor, {
    props: {
      left: LEFT,
      right,
      columns,
      options: OPTIONS,
      'onUpdate:left': (v: LayoutFieldSchema[]) => wrapper.setProps({ left: v }),
      'onUpdate:right': (v: LayoutFieldSchema[]) => wrapper.setProps({ right: v }),
      'onUpdate:columns': (v: boolean) => wrapper.setProps({ columns: v }),
    },
    global: {
      stubs: {
        LabelSectionEditor: { props: ['modelValue'], template: '<div class="section" />' },
        QToggle: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<button class="toggle" @click="$emit(\'update:modelValue\', !modelValue)" />',
        },
      },
    },
  })
  return wrapper
}

describe('LabelColumnsEditor', () => {
  it('shows a single list while the columns are off', () => {
    const wrapper = mountEditor(false)

    expect(wrapper.findAll('.section')).toHaveLength(1)
  })

  it('shows the left and the right list while the columns are on', () => {
    const wrapper = mountEditor(true, RIGHT)

    expect(wrapper.findAll('.section')).toHaveLength(2)
    expect(wrapper.text()).toContain('Levý sloupec')
    expect(wrapper.text()).toContain('Pravý sloupec')
  })

  it('turns the columns on keeping the left lines and an empty right column', async () => {
    const wrapper = mountEditor(false)

    await wrapper.find('.toggle').trigger('click')

    expect(wrapper.props('columns')).toBe(true)
    expect(wrapper.props('left')).toEqual(LEFT)
    expect(wrapper.props('right')).toEqual([])
  })

  it('drops the right column when the columns are turned off', async () => {
    const wrapper = mountEditor(true, RIGHT)

    await wrapper.find('.toggle').trigger('click')

    expect(wrapper.props('columns')).toBe(false)
    expect(wrapper.props('right')).toEqual([])
    expect(wrapper.props('left')).toEqual(LEFT)
  })
})
