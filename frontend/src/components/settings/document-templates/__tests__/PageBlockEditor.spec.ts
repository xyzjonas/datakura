import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { PageSchema } from '@/client'
import PageBlockEditor from '../PageBlockEditor.vue'

const mountEditor = (page: Required<PageSchema>) =>
  mount(PageBlockEditor, {
    props: { modelValue: page, fonts: [{ key: 'system', label: 'Systémové' }] },
    global: {
      stubs: {
        LayoutBlock: { template: '<div><slot /></div>' },
        LogoUpload: true,
        QSelect: true,
        QBtn: {
          emits: ['click'],
          template: '<button @click="$emit(\'click\')" />',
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

const page = (): Required<PageSchema> => ({
  margin_top: 30,
  margin_right: 30,
  margin_bottom: 30,
  margin_left: 30,
  font: 'system',
  font_size: 11,
  logo: null,
  signature: null,
})

describe('PageBlockEditor', () => {
  it.each([
    ['0', 0],
    ['25', 25],
    ['-5', 0],
    ['999', 200],
    ['', 0],
    ['abc', 0],
  ])('margin input "%s" -> %s px', async (input, expected) => {
    const wrapper = mountEditor(page())

    await wrapper.find('[data-test="margin_left"]').setValue(input)

    expect((wrapper.props('modelValue') as Required<PageSchema>).margin_left).toBe(expected)
  })

  it.each([
    ['14', 14],
    ['5', 6],
    ['999', 72],
    ['', 11],
    ['abc', 11],
  ])('base font size input "%s" -> %s px', async (input, expected) => {
    const wrapper = mountEditor(page())

    await wrapper.find('[data-test="page-font-size"]').setValue(input)

    expect((wrapper.props('modelValue') as Required<PageSchema>).font_size).toBe(expected)
  })

  it('edits each side independently', async () => {
    const wrapper = mountEditor(page())

    await wrapper.find('[data-test="margin_top"]').setValue('1')
    await wrapper.find('[data-test="margin_bottom"]').setValue('2')

    expect(wrapper.props('modelValue')).toEqual({
      margin_top: 1,
      margin_right: 30,
      margin_bottom: 2,
      margin_left: 30,
      font: 'system',
      font_size: 11,
      logo: null,
      signature: null,
    })
  })

  it('asks to apply the page settings to all documents', async () => {
    const wrapper = mountEditor(page())

    await wrapper.find('[data-test="apply-page"]').trigger('click')

    expect(wrapper.emitted('apply-to-all')).toHaveLength(1)
  })
})
