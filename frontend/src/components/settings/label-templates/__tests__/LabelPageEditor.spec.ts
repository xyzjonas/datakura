import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { LabelPageSchema } from '@/client'
import LabelPageEditor from '../LabelPageEditor.vue'

const page = (): Required<LabelPageSchema> => ({
  width_mm: 100,
  height_mm: 50,
  dpi: 203,
  margin_mm: 3,
  valign: 'between',
  barcode_height_mm: 12,
})

const mountEditor = () => {
  const wrapper = mount(LabelPageEditor, {
    props: {
      modelValue: page(),
      'onUpdate:modelValue': (value: Required<LabelPageSchema>) =>
        wrapper.setProps({ modelValue: value }),
    },
    global: {
      stubs: {
        LayoutBlock: { template: '<div><slot /></div>' },
        QBtnToggle: {
          props: ['options', 'modelValue'],
          emits: ['update:modelValue'],
          template:
            '<div><button v-for="o in options" :key="o.value" class="opt" @click="$emit(\'update:modelValue\', o.value)">{{ o.label }}</button></div>',
        },
        QInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
      },
    },
  })
  return wrapper
}

const current = (wrapper: ReturnType<typeof mountEditor>) =>
  wrapper.props('modelValue') as Required<LabelPageSchema>

describe('LabelPageEditor', () => {
  it.each([
    ['width_mm', '76', 76],
    ['height_mm', '30', 30],
    ['margin_mm', '0', 0],
    ['barcode_height_mm', '9', 9],
    ['width_mm', '75.6', 76], // whole mm only
  ])('sets %s from "%s"', async (key, input, expected) => {
    const wrapper = mountEditor()

    await wrapper.find(`[data-test="${key}"]`).setValue(input)

    expect(current(wrapper)[key as 'width_mm']).toBe(expected)
  })

  it.each([[''], ['abc']])('keeps the value on a non-number "%s"', async (input) => {
    const wrapper = mountEditor()

    await wrapper.find('[data-test="width_mm"]').setValue(input)

    expect(current(wrapper).width_mm).toBe(100)
  })

  it('picks the resolution and the vertical alignment', async () => {
    const wrapper = mountEditor()

    await wrapper.findAll('[data-test="dpi"] .opt')[1]!.trigger('click')
    await wrapper.findAll('[data-test="valign"] .opt')[0]!.trigger('click')

    expect(current(wrapper)).toMatchObject({ dpi: 300, valign: 'top' })
  })
})
