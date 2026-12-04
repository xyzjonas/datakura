import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import CreditNoteTransitionDialog from '../CreditNoteTransitionDialog.vue'

installQuasarPlugin()

const mountDialog = (action: 'confirmed' | 'rejected') =>
  mount(CreditNoteTransitionDialog, {
    props: { action, show: true },
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })

describe('CreditNoteTransitionDialog', () => {
  it('confirms with the date, today by default', async () => {
    const wrapper = mountDialog('confirmed')
    await flushPromises()

    await wrapper.get('[data-test="transition-submit"]').trigger('click')

    expect(wrapper.emitted('submit')).toEqual([[new Date().toISOString().split('T')[0]]])
  })

  it('confirms with a chosen date', async () => {
    const wrapper = mountDialog('confirmed')
    await wrapper.get('[data-test="confirmed-date"]').setValue('2025-12-31')

    await wrapper.get('[data-test="transition-submit"]').trigger('click')

    expect(wrapper.emitted('submit')).toEqual([['2025-12-31']])
  })

  it('cannot confirm without a date', async () => {
    const wrapper = mountDialog('confirmed')
    await wrapper.get('[data-test="confirmed-date"]').setValue('')

    expect(wrapper.get('[data-test="transition-submit"]').attributes('disabled')).toBeDefined()
  })

  it('rejecting asks for no date', () => {
    const wrapper = mountDialog('rejected')

    expect(wrapper.find('[data-test="confirmed-date"]').exists()).toBe(false)
    expect(wrapper.get('[data-test="transition-submit"]').attributes('disabled')).toBeUndefined()
  })
})
