import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import InvoiceStatusBadge from '../InvoiceStatusBadge.vue'

installQuasarPlugin()

describe('InvoiceStatusBadge', () => {
  it.each([
    ['awaiting_payment', 'Čeká na úhradu'],
    ['paid', 'Uhrazeno'],
    ['something_new', 'something_new'],
  ])('renders %s as "%s"', (status, label) => {
    const wrapper = mount(InvoiceStatusBadge, { props: { status: status as never } })

    expect(wrapper.get('[data-test="invoice-status"]').text()).toBe(label)
  })
})
