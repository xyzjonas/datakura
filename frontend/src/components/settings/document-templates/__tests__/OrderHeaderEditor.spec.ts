import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { OrderHeaderBlockSchema } from '@/client'
import OrderHeaderEditor from '../OrderHeaderEditor.vue'

const mountEditor = (modelValue: Required<OrderHeaderBlockSchema>) =>
  mount(OrderHeaderEditor, {
    props: { modelValue, options: [{ key: 'order_code', label: 'Objednávka' }] },
    global: {
      stubs: {
        FieldListEditor: { template: '<div data-test="field-list" />' },
        QBtnToggle: {
          props: ['modelValue', 'options'],
          emits: ['update:modelValue'],
          template:
            '<div data-test="order-header-align"><button v-for="o in options" :key="o.value" :data-value="o.value" @click="$emit(\'update:modelValue\', o.value)" /></div>',
        },
        QToggle: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
        },
      },
    },
  })

describe('OrderHeaderEditor', () => {
  it.each([
    [true, true],
    [false, false],
  ])('enabled=%s shows the field list: %s', (enabled, visible) => {
    const wrapper = mountEditor({ enabled, fields: [], align: 'left' })

    expect(wrapper.find('[data-test="field-list"]').exists()).toBe(visible)
  })

  it('toggling edits the block in place', async () => {
    const block: Required<OrderHeaderBlockSchema> = { enabled: false, fields: [], align: 'left' }
    const wrapper = mountEditor(block)

    await wrapper.find('input[type="checkbox"]').setValue(true)

    expect(block.enabled).toBe(true)
  })

  it.each(['left', 'right', 'between'] as const)('align toggle sets %s', async (align) => {
    const block = {
      enabled: true,
      fields: [],
      align: align === 'left' ? 'right' : 'left',
    } as Required<OrderHeaderBlockSchema>
    const wrapper = mountEditor(block)

    await wrapper.find(`[data-value="${align}"]`).trigger('click')

    expect(block.align).toBe(align)
  })
})
