import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { OutboundOrderShippingSchema } from '@/client'
import ShippingCard from '../ShippingCard.vue'

installQuasarPlugin()

const stubs = {
  ForegroundPanel: { template: '<div><slot name="header" /><slot /></div>' },
  QBtn: { template: '<button type="button"><slot /></button>' },
  QIcon: { template: '<i />' },
  QTooltip: { template: '<span />' },
  CopyToClipBoardButton: { template: '<span />' },
}

const shipping = {
  id: 1,
  shipping_type: { id: 1, name: 'Balík PPL', created: '', changed: '' },
  package_number: 'PKG-1',
  width: 10,
  height: 20,
  depth: 30,
  name: 'Svitlana Zherstenko',
  state: 'CZ',
  city: 'LITOVEL',
  street: 'Tři Dvory 98',
  postal_code: '78401',
  email: 'zherstenko@brazzale.cz',
  phone: '+420 770 181 044',
  price: 100,
  price_with_vat: 121,
  created: '',
  changed: '',
} as OutboundOrderShippingSchema

const mountCard = (props: Partial<InstanceType<typeof ShippingCard>['$props']> = {}) =>
  mount(ShippingCard, {
    props: { shipping, weight: 35.1, editable: true, ...props },
    global: { stubs },
  })

describe('ShippingCard', () => {
  it('is rendered for an empty shipping', () => {
    const wrapper = mountCard({
      shipping: {
        ...shipping,
        shipping_type: null,
        package_number: '',
        name: '',
        width: null,
        height: null,
        depth: null,
        price: null,
        price_with_vat: null,
      },
    })

    expect(wrapper.get('[data-testid="shipping-type"]').text()).toBe('Typ dopravy nezadán')
    expect(wrapper.get('[data-testid="shipping-weight"]').text()).toBe('35.10 kg')
    expect(wrapper.get('[data-testid="shipping-dimensions"]').text()).toBe('rozměry nezadány')
  })

  it('renders type, dimensions, derived weight, address, no prices', () => {
    const wrapper = mountCard()

    expect(wrapper.text()).toContain('Balík PPL')
    expect(wrapper.text()).toContain('PKG-1')
    expect(wrapper.get('[data-testid="shipping-dimensions"]').text()).toBe('10 × 20 × 30 cm')
    expect(wrapper.get('[data-testid="shipping-weight"]').text()).toBe('35.10 kg')
    expect(wrapper.get('[data-testid="shipping-address"]').text()).toContain('78401 LITOVEL')
    expect(wrapper.find('[data-testid="shipping-price"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="shipping-price-vat"]').exists()).toBe(false)
  })

  it('handles missing dimensions and prices', () => {
    const wrapper = mountCard({
      shipping: {
        ...shipping,
        width: null,
        height: null,
        depth: null,
        price: null,
        price_with_vat: null,
        package_number: '',
      },
    })

    expect(wrapper.get('[data-testid="shipping-dimensions"]').text()).toBe('rozměry nezadány')
    expect(wrapper.text()).not.toContain('Cena')
    expect(wrapper.text()).not.toContain('číslo balíku')
  })

  it('shows both sets only when the contact is separate', () => {
    expect(mountCard().find('[data-testid="shipping-contact"]').exists()).toBe(false)

    const wrapper = mountCard({
      shipping: {
        ...shipping,
        has_separate_contact: true,
        contact_name: 'Office Worker',
        contact_city: 'Brno',
        contact_postal_code: '60200',
      } as OutboundOrderShippingSchema,
    })

    expect(wrapper.get('[data-testid="shipping-contact"]').text()).toContain('Office Worker')
    expect(wrapper.get('[data-testid="shipping-contact"]').text()).toContain('60200 Brno')
    expect(wrapper.get('[data-testid="shipping-address"]').text()).toContain('78401 LITOVEL')
  })

  it('emits edit', async () => {
    const wrapper = mountCard()

    await wrapper.get('[data-testid="shipping-edit"]').trigger('click')

    expect(wrapper.emitted('edit')).toHaveLength(1)
  })

  it('renders the edit button in the header, not in the body', () => {
    const wrapper = mountCard()

    expect(
      wrapper.find('[data-testid="shipping-header"] [data-testid="shipping-edit"]').exists(),
    ).toBe(true)
    expect(wrapper.findAll('[data-testid="shipping-edit"]')).toHaveLength(1)
  })

  it('has no remove action at all', () => {
    expect(mountCard().find('[data-testid="shipping-remove"]').exists()).toBe(false)
  })

  it('has no actions when not editable', () => {
    const wrapper = mountCard({ editable: false })

    expect(wrapper.find('[data-testid="shipping-edit"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="shipping-remove"]').exists()).toBe(false)
  })
})
