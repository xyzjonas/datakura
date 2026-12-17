import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import InvoiceConfirmDialog from '../InvoiceConfirmDialog.vue'
import InvoiceStatusBadge from '../InvoiceStatusBadge.vue'

installQuasarPlugin()

describe('InvoiceStatusBadge', () => {
  it.each([
    ['awaiting_confirmation', 'Čeká na potvrzení'],
    ['confirmed', 'Potvrzeno'],
    ['paid', 'Uhrazeno'],
    ['something_new', 'something_new'],
  ])('renders %s as "%s"', (status, label) => {
    const wrapper = mount(InvoiceStatusBadge, { props: { status: status as never } })

    expect(wrapper.get('[data-test="invoice-status"]').text()).toBe(label)
  })
})

describe('InvoiceConfirmDialog', () => {
  it('stays closed until shown', () => {
    const wrapper = mount(InvoiceConfirmDialog, {
      props: { show: false, date: '2026-04-30' },
    })

    expect(wrapper.find('[data-test="confirm-duzp"]').exists()).toBe(false)
  })
})
