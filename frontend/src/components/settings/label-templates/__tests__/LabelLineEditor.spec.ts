import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import LabelLineEditor from '../LabelLineEditor.vue'

const OPTIONS: CatalogFieldSchema[] = [
  { key: 'product_name', label: 'Název' },
  { key: 'product_code', label: 'Kód' },
  { key: 'norm', label: 'Norma' },
]

type Value = LayoutFieldSchema | null

const mountEditor = (modelValue: Value, barcode = false) => {
  const wrapper = mount(LabelLineEditor, {
    props: {
      modelValue,
      options: OPTIONS,
      barcode,
      'onUpdate:modelValue': (value: Value) => wrapper.setProps({ modelValue: value }),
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

const value = (wrapper: ReturnType<typeof mountEditor>) => wrapper.props('modelValue') as Value
const has = (wrapper: ReturnType<typeof mountEditor>, test: string) =>
  wrapper.find(`[data-test="${test}"]`).exists()

describe('LabelLineEditor', () => {
  it('offers the picker for an empty line and no editor', () => {
    const wrapper = mountEditor(null)

    expect(has(wrapper, 'line')).toBe(false)
    expect(has(wrapper, 'add-field')).toBe(true)
    expect(wrapper.text()).toContain('Řádek se netiskne')
  })

  it('picks an attribute with its caption hidden', async () => {
    const wrapper = mountEditor(null)

    await wrapper.findAll('.option')[1]!.trigger('click')

    expect(value(wrapper)).toEqual({ key: 'product_code', label: 'Kód', show_label: false })
    expect(has(wrapper, 'line')).toBe(true)
  })

  it('picks a static text', async () => {
    const wrapper = mountEditor(null)

    await wrapper.find('[data-test="add-static"]').trigger('click')

    expect(value(wrapper)).toEqual({ text: 'text', show_label: false })
  })

  it('starts a composite from the first two attributes, joined by a space', async () => {
    const wrapper = mountEditor(null)

    await wrapper.find('[data-test="add-composite"]').trigger('click')

    expect(value(wrapper)).toMatchObject({
      separator: ' ',
      direction: 'row',
      parts: [
        { key: 'product_name', show_label: false },
        { key: 'product_code', show_label: false },
      ],
    })
  })

  it('removes the line', async () => {
    const wrapper = mountEditor({ key: 'norm', label: 'Norma' })

    await wrapper.find('[data-test="remove"]').trigger('click')

    expect(value(wrapper)).toBeNull()
    expect(has(wrapper, 'add-field')).toBe(true)
  })

  describe('text line', () => {
    it('has no barcode, no gray and no composite-direction toggle', () => {
      const wrapper = mountEditor({ key: 'norm', label: 'Norma' })

      expect(has(wrapper, 'toggle-bold')).toBe(true)
      expect(has(wrapper, 'font-size')).toBe(true)
      expect(has(wrapper, 'toggle-barcode')).toBe(false)
      expect(has(wrapper, 'toggle-muted')).toBe(false)
    })

    it('shows a composite with its separator but only captions per part', () => {
      const wrapper = mountEditor({
        show_label: false,
        separator: ' | ',
        parts: [
          { key: 'norm', label: 'Norma', show_label: false },
          { key: 'product_code', label: 'Kód', show_label: false },
        ],
      })

      expect(has(wrapper, 'separator')).toBe(true)
      expect(has(wrapper, 'toggle-direction')).toBe(false)
      expect(wrapper.findAll('[data-test="part"]')).toHaveLength(2)
      // no barcode / gray / weight / size inside the parts, only the line's own
      expect(has(wrapper, 'toggle-barcode')).toBe(false)
      expect(has(wrapper, 'toggle-muted')).toBe(false)
      expect(wrapper.findAll('[data-test="toggle-bold"]')).toHaveLength(1)
      expect(wrapper.findAll('[data-test="font-size"]')).toHaveLength(1)
    })

    it('treats an empty composite as a composite', () => {
      const wrapper = mountEditor({ show_label: false, parts: [] })

      expect(has(wrapper, 'add-field')).toBe(true)
      expect(has(wrapper, 'separator')).toBe(true)
    })
  })

  describe('main (barcode) line', () => {
    it('starts as a barcode with its value under it', async () => {
      const wrapper = mountEditor(null, true)

      await wrapper.findAll('.option')[1]!.trigger('click')

      expect(value(wrapper)).toEqual({
        key: 'product_code',
        label: 'Kód',
        show_label: false,
        barcode: true,
        barcode_text: true,
      })
    })

    it('also makes a static text a barcode', async () => {
      const wrapper = mountEditor(null, true)

      await wrapper.find('[data-test="add-static"]').trigger('click')

      expect(value(wrapper)).toMatchObject({ text: 'text', barcode: true, barcode_text: true })
    })

    it('has no composite option', () => {
      const wrapper = mountEditor(null, true)

      expect(has(wrapper, 'add-composite')).toBe(false)
    })

    it('toggles the barcode and its plain value', async () => {
      const wrapper = mountEditor({ key: 'norm', barcode: true, barcode_text: true }, true)

      await wrapper.find('[data-test="toggle-barcode-text"]').trigger('click')
      expect(value(wrapper)).toMatchObject({ barcode: true, barcode_text: false })

      await wrapper.find('[data-test="toggle-barcode"]').trigger('click')
      expect(value(wrapper)).toMatchObject({ barcode: false })
      expect(has(wrapper, 'toggle-barcode-text')).toBe(false)
      expect(has(wrapper, 'toggle-muted')).toBe(false)
    })
  })
})
