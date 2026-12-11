import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { SignatureBlockSchema } from '@/client'
import SignatureEditor from '../SignatureEditor.vue'

const mountEditor = (signature: Required<SignatureBlockSchema>, image: string | null) =>
  mount(SignatureEditor, {
    props: { modelValue: signature, image },
    global: {
      stubs: {
        LayoutBlock: { template: '<div><slot /></div>' },
        LogoUpload: {
          props: ['modelValue', 'name'],
          emits: ['update:modelValue'],
          template:
            '<button :data-name="name" @click="$emit(\'update:modelValue\', \'data:image/png;base64,BBBB\')" />',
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

describe('SignatureEditor', () => {
  it('edits the signee', async () => {
    const wrapper = mountEditor({ enabled: true, signee: '' }, null)

    await wrapper.find('input').setValue('Ing. Novák')

    expect(wrapper.props('modelValue').signee).toBe('Ing. Novák')
  })

  it('uploads the image into its own model, apart from the block settings', async () => {
    const wrapper = mountEditor({ enabled: true, signee: '' }, null)

    await wrapper.find('button[data-name="signature"]').trigger('click')

    expect(wrapper.emitted('update:image')).toEqual([['data:image/png;base64,BBBB']])
    expect(wrapper.props('modelValue')).toEqual({ enabled: true, signee: '' })
  })
})
