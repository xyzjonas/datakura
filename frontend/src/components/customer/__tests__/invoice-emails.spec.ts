import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import CustomerContactForm from '../CustomerContactForm.vue'

installQuasarPlugin()

describe('CustomerContactForm', () => {
  const customer = {
    email: 'main@x.cz',
    phone: '',
    street: '',
    city: '',
    postal_code: '',
    state: 'CZ',
  }

  it.each(['a@x.cz, b@y.cz', ''])('shows the billing e-mail "%s" read-only', (invoice_emails) => {
    const wrapper = mount(CustomerContactForm, {
      props: { modelValue: { ...customer, invoice_emails }, readonly: true },
    })

    const input = wrapper.get('input[data-test="invoice-emails"]')
    expect((input.element as HTMLInputElement).value).toBe(invoice_emails)
    expect(wrapper.text()).toContain('Fakturační e-mail')
  })
})
