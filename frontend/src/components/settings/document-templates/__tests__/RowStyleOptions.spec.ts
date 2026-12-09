import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { LayoutFieldSchema } from '@/client'
import RowStyleOptions from '../RowStyleOptions.vue'

const mountOptions = (field: LayoutFieldSchema) =>
  mount(RowStyleOptions, {
    props: { modelValue: field },
    global: {
      stubs: {
        QBtn: { template: '<button><slot /></button>' },
        QTooltip: true,
        QInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
      },
    },
  })

const field = (): LayoutFieldSchema => ({ key: 'name', underline: false, margin_bottom: 0 })

describe('RowStyleOptions', () => {
  it('toggles the underline', async () => {
    const wrapper = mountOptions(field())

    await wrapper.find('[data-test="toggle-underline"]').trigger('click')

    expect(wrapper.props('modelValue').underline).toBe(true)
  })

  it.each([
    ['12', 12],
    ['0', 0],
    ['-5', 0],
    ['250', 100],
    ['abc', 0],
    ['', 0],
    ['7.6', 8],
  ])('margin input %j is stored as %j (0-100 px)', async (typed, stored) => {
    const wrapper = mountOptions(field())

    await wrapper.find('input').setValue(typed)

    expect(wrapper.props('modelValue').margin_bottom).toBe(stored)
  })
})
