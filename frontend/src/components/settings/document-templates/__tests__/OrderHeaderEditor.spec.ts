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
    const wrapper = mountEditor({ enabled, fields: [] })

    expect(wrapper.find('[data-test="field-list"]').exists()).toBe(visible)
  })

  it('toggling edits the block in place', async () => {
    const block = { enabled: false, fields: [] }
    const wrapper = mountEditor(block)

    await wrapper.find('input[type="checkbox"]').setValue(true)

    expect(block.enabled).toBe(true)
  })
})
