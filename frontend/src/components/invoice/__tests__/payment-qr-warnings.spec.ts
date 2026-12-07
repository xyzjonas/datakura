import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import PaymentQrWarnings from '@/components/invoice/PaymentQrWarnings.vue'

const stubs = {
  QBanner: { template: '<div><slot name="avatar" /><slot /></div>' },
  QIcon: { template: '<i />' },
}

const mountBanner = (issues: { code: string; severity: string; message: string }[]) =>
  mount(PaymentQrWarnings, { props: { issues }, global: { stubs } })

describe('PaymentQrWarnings', () => {
  it('renders nothing without issues', () => {
    expect(mountBanner([]).find('[data-test="payment-qr-banner"]').exists()).toBe(false)
    expect(mountBanner([]).html()).not.toContain('QR')
  })

  it.each([
    ['error', 'nelze vytvořit'],
    ['warning', 'upozornění'],
  ])('uses the %s heading', (severity, heading) => {
    const wrapper = mountBanner([{ code: 'x', severity, message: 'Something' }])
    expect(wrapper.text()).toContain(heading)
    expect(wrapper.text()).toContain('Something')
  })

  it('lists every issue', () => {
    const wrapper = mountBanner([
      { code: 'missing_iban', severity: 'error', message: 'empty IBAN' },
      { code: 'other', severity: 'warning', message: 'careful' },
    ])
    expect(wrapper.findAll('li')).toHaveLength(2)
    expect(wrapper.get('[data-test="payment-qr-issue-missing_iban"]').text()).toBe('empty IBAN')
  })
})
