import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import TextBlockEditor from '../TextBlockEditor.vue'

const placeholders = [
  { key: 'issue_note_code', label: 'Kód výdejky' },
  { key: 'issued_date', label: 'Datum vydání' },
]

const mountEditor = (text: string) =>
  mount(TextBlockEditor, {
    props: {
      modelValue: { enabled: true, text, align: 'left' },
      title: 'Text před podpisem',
      testPrefix: 'text-top',
      placeholders,
    },
    global: {
      stubs: {
        LayoutBlock: { template: '<div><slot /></div>' },
        FooterTextEditor: { template: '<div />' },
        QBtnToggle: {
          props: ['modelValue', 'options'],
          emits: ['update:modelValue'],
          template:
            '<div data-test="text-top-align"><i v-for="o in options" :key="o.value" :class="o.value" @click="$emit(\'update:modelValue\', o.value)" /></div>',
        },
        QChip: {
          props: ['label'],
          emits: ['click'],
          template: '<button @click="$emit(\'click\')">{{ label }}</button>',
        },
      },
    },
  })

describe('TextBlockEditor', () => {
  it.each([
    ['', '{{issue_note_code}}'],
    ['Vydáno', 'Vydáno {{issue_note_code}}'],
    ['Vydáno ', 'Vydáno {{issue_note_code}}'],
    ['Řádek\n', 'Řádek\n{{issue_note_code}}'],
  ])('inserts the placeholder after %j', async (text, expected) => {
    const wrapper = mountEditor(text)

    await wrapper.findAll('button')[0]!.trigger('click')

    expect(wrapper.props('modelValue')).toEqual({ enabled: true, text: expected, align: 'left' })
  })

  it('offers a chip per placeholder', () => {
    const wrapper = mountEditor('')

    expect(wrapper.findAll('button').map((b) => b.text())).toEqual(['Kód výdejky', 'Datum vydání'])
  })

  it.each(['left', 'middle', 'right'])('sets the alignment to %s', async (align) => {
    const wrapper = mountEditor('x')

    await wrapper.find(`[data-test="text-top-align"] i.${align}`).trigger('click')

    expect(wrapper.props('modelValue')).toEqual({ enabled: true, text: 'x', align })
  })
})
