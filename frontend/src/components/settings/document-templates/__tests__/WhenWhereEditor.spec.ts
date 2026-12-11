import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import WhenWhereEditor from '../WhenWhereEditor.vue'

describe('WhenWhereEditor', () => {
  it('writes the place and alignment into the block', async () => {
    const wrapper = mount(WhenWhereEditor, {
      props: { modelValue: { enabled: true, place: '', align: 'left' as const } },
      global: {
        stubs: {
          LayoutBlock: { template: '<div><slot /></div>' },
          QInput: {
            props: ['modelValue'],
            emits: ['update:modelValue'],
            template:
              '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
          },
          QBtnToggle: {
            props: ['modelValue', 'options'],
            emits: ['update:modelValue'],
            template:
              '<button v-for="o in options" :key="o.value" :data-align="o.value" @click="$emit(\'update:modelValue\', o.value)" />',
          },
        },
      },
    })

    await wrapper.find('input').setValue('Brno')
    await wrapper.find('button[data-align="right"]').trigger('click')

    expect(wrapper.props('modelValue')).toEqual({ enabled: true, place: 'Brno', align: 'right' })
  })
})
