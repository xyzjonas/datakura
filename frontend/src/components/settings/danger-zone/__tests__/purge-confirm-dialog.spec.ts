import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import PurgeConfirmDialog from '../PurgeConfirmDialog.vue'

const stubs = {
  QDialog: { template: '<div><slot /></div>' },
  QCard: { template: '<div><slot /></div>' },
  QCardSection: { template: '<div><slot /></div>' },
  QCardActions: { template: '<div><slot /></div>' },
  QInput: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input data-test="purge-confirm-input" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  QBtn: {
    props: ['disable'],
    emits: ['click'],
    template:
      '<button :data-test="$attrs[\'data-test\']" :disabled="disable" @click="$emit(\'click\')" />',
  },
}

const mountDialog = () =>
  mount(PurgeConfirmDialog, {
    props: { modelValue: true, warehouseName: 'Main' },
    global: { stubs, directives: { 'close-popup': {} } },
  })

describe('PurgeConfirmDialog', () => {
  it.each(['', 'main', 'Mai', 'Main2'])('keeps the button disabled for "%s"', async (typed) => {
    const wrapper = mountDialog()

    await wrapper.find('[data-test="purge-confirm-input"]').setValue(typed)

    expect(wrapper.find('[data-test="purge-confirm-submit"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-test="purge-confirm-submit"]').trigger('click')
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })

  it('confirms once the exact name is typed and closes itself', async () => {
    const wrapper = mountDialog()

    await wrapper.find('[data-test="purge-confirm-input"]').setValue(' Main ')
    await wrapper.find('[data-test="purge-confirm-submit"]').trigger('click')

    expect(wrapper.emitted('confirm')).toHaveLength(1)
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
  })
})
