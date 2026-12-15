import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { CatalogFieldSchema } from '@/client'
import LabelSectionRow from '../LabelSectionRow.vue'
import type { LabelSection } from '../types'

const OPTIONS: CatalogFieldSchema[] = [{ key: 'product_name', label: 'Název' }]

const mountRow = (section: LabelSection) => {
  const wrapper = mount(LabelSectionRow, {
    props: {
      modelValue: section,
      options: OPTIONS,
      'onUpdate:modelValue': (value: LabelSection) => wrapper.setProps({ modelValue: value }),
    },
    global: {
      stubs: {
        LabelSectionEditor: {
          props: { modelValue: Array, barcode: Boolean },
          template: '<div class="editor" :data-barcode="!!barcode" />',
        },
        QBtnToggle: {
          props: ['options', 'modelValue'],
          emits: ['update:modelValue'],
          template:
            '<div><button v-for="o in options" :key="o.value" class="opt" @click="$emit(\'update:modelValue\', o.value)">{{ o.label }}</button></div>',
        },
      },
    },
  })
  return wrapper
}

const current = (wrapper: ReturnType<typeof mountRow>) =>
  wrapper.props('modelValue') as LabelSection

describe('LabelSectionRow', () => {
  it('shows one list (allowing barcodes) for a single column', () => {
    const wrapper = mountRow({ columns: [[{ text: 'a' }]], align: 'center' })

    expect(wrapper.findAll('.editor')).toHaveLength(1)
    expect(wrapper.find('.editor').attributes('data-barcode')).toBe('true')
  })

  it('shows two lists (no barcodes) for two columns', () => {
    const wrapper = mountRow({ columns: [[{ text: 'a' }], [{ text: 'b' }]], align: 'left' })

    expect(wrapper.findAll('.editor')).toHaveLength(2)
    expect(wrapper.findAll('.editor').every((e) => e.attributes('data-barcode') === 'false')).toBe(
      true,
    )
    expect(wrapper.text()).toContain('Levý sloupec')
    expect(wrapper.text()).toContain('Pravý sloupec')
  })

  it('adds an empty second column keeping the first', async () => {
    const wrapper = mountRow({ columns: [[{ text: 'a' }]], align: 'center' })

    await wrapper.findAll('[data-test="columns"] .opt')[1]!.trigger('click')

    expect(current(wrapper).columns).toEqual([[{ text: 'a' }], []])
  })

  it('drops the second column and its lines', async () => {
    const wrapper = mountRow({ columns: [[{ text: 'a' }], [{ text: 'b' }]], align: 'center' })

    await wrapper.findAll('[data-test="columns"] .opt')[0]!.trigger('click')

    expect(current(wrapper).columns).toEqual([[{ text: 'a' }]])
  })

  it.each([
    [0, 'left'],
    [1, 'center'],
    [2, 'right'],
    [3, 'between'],
  ])('picks the alignment #%i', async (index, align) => {
    const wrapper = mountRow({ columns: [[]], align: 'center' })

    await wrapper.findAll('[data-test="align"] .opt')[index]!.trigger('click')

    expect(current(wrapper).align).toBe(align)
  })
})
