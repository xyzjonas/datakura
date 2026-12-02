import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import LabelSectionEditor from '../LabelSectionEditor.vue'

const OPTIONS: CatalogFieldSchema[] = [
  { key: 'product_name', label: 'Název' },
  { key: 'product_code', label: 'Kód' },
  { key: 'norm', label: 'Norma' },
]

const mountEditor = (modelValue: LayoutFieldSchema[], barcode = false) => {
  const wrapper = mount(LabelSectionEditor, {
    props: {
      modelValue,
      options: OPTIONS,
      barcode,
      'onUpdate:modelValue': (value: LayoutFieldSchema[]) =>
        wrapper.setProps({ modelValue: value }),
    },
    global: {
      stubs: {
        QBtn: {
          props: ['disable'],
          emits: ['click'],
          template: '<button :disabled="disable" @click="$emit(\'click\')" />',
        },
        QInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        QTooltip: true,
        QSelect: {
          props: ['options'],
          emits: ['update:modelValue'],
          template:
            '<div><button v-for="o in options" :key="o.key" class="option" @click="$emit(\'update:modelValue\', o)">{{ o.key }}</button></div>',
        },
      },
    },
  })
  return wrapper
}

const value = (wrapper: ReturnType<typeof mountEditor>) =>
  wrapper.props('modelValue') as LayoutFieldSchema[]
const has = (wrapper: ReturnType<typeof mountEditor>, test: string) =>
  wrapper.find(`[data-test="${test}"]`).exists()

describe('LabelSectionEditor', () => {
  it('offers the picker and says nothing is printed for an empty section', () => {
    const wrapper = mountEditor([])

    expect(wrapper.findAll('[data-test="section-line"]')).toHaveLength(0)
    expect(has(wrapper, 'add-field')).toBe(true)
    expect(wrapper.text()).toContain('Nic se netiskne')
  })

  it('picks an attribute with its caption hidden', async () => {
    const wrapper = mountEditor([])

    await wrapper.findAll('.option')[1]!.trigger('click')

    expect(value(wrapper)).toEqual([{ key: 'product_code', label: 'Kód', show_label: false }])
  })

  it('adds more lines below the existing ones', async () => {
    const wrapper = mountEditor([{ key: 'norm', label: 'Norma' }])

    await wrapper.find('[data-test="add-static"]').trigger('click')
    await wrapper.findAll('.option')[0]!.trigger('click')

    expect(value(wrapper).map((l) => l.key || l.text)).toEqual(['norm', 'text', 'product_name'])
    expect(wrapper.findAll('[data-test="section-line"]')).toHaveLength(3)
  })

  it('starts a composite from the first two attributes, joined by a space', async () => {
    const wrapper = mountEditor([])

    await wrapper.find('[data-test="add-composite"]').trigger('click')

    expect(value(wrapper)[0]).toMatchObject({
      separator: ' ',
      direction: 'row',
      parts: [
        { key: 'product_name', show_label: false },
        { key: 'product_code', show_label: false },
      ],
    })
  })

  it('removes and reorders lines', async () => {
    const wrapper = mountEditor([{ key: 'norm' }, { key: 'product_code' }, { text: 'x' }])

    await wrapper.findAll('[data-test="move-down"]')[0]!.trigger('click')
    expect(value(wrapper).map((l) => l.key || l.text)).toEqual(['product_code', 'norm', 'x'])

    await wrapper.findAll('[data-test="move-up"]')[2]!.trigger('click')
    expect(value(wrapper).map((l) => l.key || l.text)).toEqual(['product_code', 'x', 'norm'])

    await wrapper.findAll('[data-test="remove"]')[1]!.trigger('click')
    expect(value(wrapper).map((l) => l.key || l.text)).toEqual(['product_code', 'norm'])
  })

  it('stops offering more lines at the limit of the API', () => {
    const wrapper = mountEditor(Array.from({ length: 6 }, (_, i) => ({ text: `l${i}` })))

    expect(has(wrapper, 'add-field')).toBe(false)
    expect(wrapper.text()).toContain('nelze')
  })

  describe('main (barcode) section', () => {
    it('starts every line as a barcode with its value under it', async () => {
      const wrapper = mountEditor([], true)

      await wrapper.findAll('.option')[1]!.trigger('click')
      await wrapper.find('[data-test="add-static"]').trigger('click')

      expect(value(wrapper)).toEqual([
        { key: 'product_code', label: 'Kód', show_label: false, barcode: true, barcode_text: true },
        { text: 'text', show_label: false, barcode: true, barcode_text: true },
      ])
    })

    it('has no composite option', () => {
      expect(has(mountEditor([], true), 'add-composite')).toBe(false)
    })
  })
})
