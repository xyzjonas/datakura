import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import LabelCreateDialog from '../LabelCreateDialog.vue'

const mocks = vi.hoisted(() => ({ ok: vi.fn(), cancel: vi.fn() }))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useDialogPluginComponent: Object.assign(
    () => ({
      dialogRef: { value: null },
      onDialogHide: vi.fn(),
      onDialogOK: mocks.ok,
      onDialogCancel: mocks.cancel,
    }),
    { emits: ['ok', 'hide'] },
  ),
}))

const targets = [
  { target: 'goods_receipt', label: 'Příjemka' },
  { target: 'issue_note', label: 'Výdejka' },
] as const

const mountDialog = () =>
  mount(LabelCreateDialog, {
    props: { targets: [...targets] },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        QCard: { template: '<div><slot /></div>' },
        QSelect: true,
        QInput: true,
        QBtn: {
          props: ['disable'],
          emits: ['click'],
          template: '<button :disabled="disable" @click="$emit(\'click\')" />',
        },
      },
    },
  })

const nameInput = (wrapper: ReturnType<typeof mountDialog>) =>
  wrapper.findComponent({ name: 'QInput' })

describe('LabelCreateDialog', () => {
  it('cannot create without a name', () => {
    const wrapper = mountDialog()

    expect(wrapper.get('[data-test="create"]').attributes('disabled')).toBeDefined()
  })

  it.each(['   ', ''])('treats the name %j as empty', async (name) => {
    const wrapper = mountDialog()

    nameInput(wrapper).vm.$emit('update:modelValue', name)
    await wrapper.vm.$nextTick()

    expect(wrapper.get('[data-test="create"]').attributes('disabled')).toBeDefined()
  })

  it('answers with the trimmed name and the first document by default', async () => {
    const wrapper = mountDialog()

    nameInput(wrapper).vm.$emit('update:modelValue', '  Velký  ')
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-test="create"]').trigger('click')

    expect(mocks.ok).toHaveBeenCalledWith({ name: 'Velký', target: 'goods_receipt' })
  })

  it('answers with the picked document', async () => {
    const wrapper = mountDialog()

    nameInput(wrapper).vm.$emit('update:modelValue', 'Expedice')
    wrapper.findComponent({ name: 'QSelect' }).vm.$emit('update:modelValue', 'issue_note')
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-test="create"]').trigger('click')

    expect(mocks.ok).toHaveBeenCalledWith({ name: 'Expedice', target: 'issue_note' })
  })
})
