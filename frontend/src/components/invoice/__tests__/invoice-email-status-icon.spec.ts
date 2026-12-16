import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import InvoiceEmailStatusIcon from '../InvoiceEmailStatusIcon.vue'

installQuasarPlugin()

describe('InvoiceEmailStatusIcon', () => {
  it.each([
    ['sent', 'positive', 'mark_email_read'],
    ['failed', 'negative', 'warning'],
  ] as const)('renders %s as a %s icon', (status, color, icon) => {
    const wrapper = mount(InvoiceEmailStatusIcon, { props: { status } })

    const el = wrapper.find(`[data-test="invoice-email-${status}"]`)
    expect(el.exists()).toBe(true)
    expect(el.classes()).toContain(`text-${color}`)
    expect(el.text()).toContain(icon)
  })

  it.each([
    [undefined, '24px'],
    ['14px', '14px'],
  ])('size %s renders %s', (size, expected) => {
    const wrapper = mount(InvoiceEmailStatusIcon, { props: { status: 'sent', size } })

    expect(wrapper.find('.q-icon').attributes('style')).toContain(`font-size: ${expected}`)
  })

  it.each([null, undefined])('renders nothing for %s', (status) => {
    const wrapper = mount(InvoiceEmailStatusIcon, { props: { status } })

    expect(wrapper.find('.q-icon').exists()).toBe(false)
  })
})
