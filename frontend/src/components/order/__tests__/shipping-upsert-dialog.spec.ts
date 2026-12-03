import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { ContactPersonSchema } from '@/client'
import { emptyAddress, emptyShippingForm, type ShippingForm } from '@/utils/shipping-form'
import ShippingUpsertDialog from '../ShippingUpsertDialog.vue'

installQuasarPlugin()

const type = { id: 3, name: 'Balík PPL', created: '', changed: '' }

const stubs = {
  QDialog: { template: '<div><slot /></div>' },
  QCard: { template: '<div><slot /></div>' },
  QForm: { template: '<form @submit.prevent="$emit(\'submit\')"><slot /></form>' },
  QInput: {
    props: { modelValue: null, readonly: Boolean },
    template: '<input :value="modelValue" :readonly="readonly" />',
  },
  QSelect: { template: '<select />' },
  QToggle: {
    props: { modelValue: Boolean },
    emits: ['update:modelValue'],
    template:
      '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
  },
  QBtn: { template: '<button type="button"><slot /></button>' },
  ShippingTypeSelect: { template: '<div />' },
}

const formWith = (overrides: Partial<ShippingForm> = {}): ShippingForm => ({
  ...emptyShippingForm(),
  ...overrides,
})

const mountDialog = (form: ShippingForm, props: Record<string, unknown> = {}) =>
  mount(ShippingUpsertDialog, {
    props: { show: true, modelValue: form, weight: 35.1, ...props },
    global: { stubs, directives: { 'close-popup': {} } },
  })

describe('ShippingUpsertDialog', () => {
  it('shows the derived weight as a readonly value', () => {
    const wrapper = mountDialog(emptyShippingForm())

    const weight = wrapper.get('[data-testid=\"shipping-weight\"]').element as HTMLInputElement
    expect(weight.value).toBe('35.10')
    expect(weight.readOnly).toBe(true)
  })

  it('submits the body with the type id', async () => {
    const wrapper = mountDialog(
      formWith({ shipping_type: type, address: { ...emptyAddress(), city: 'LITOVEL' } }),
    )

    await wrapper.find('form').trigger('submit')

    const [[body]] = wrapper.emitted('submit') as unknown as [[Record<string, unknown>]]
    expect(body).toMatchObject({ shipping_type_id: 3, city: 'LITOVEL', width: null })
    expect(body).not.toHaveProperty('weight')
  })

  it('submits even without a shipping type', async () => {
    const wrapper = mountDialog(emptyShippingForm())

    await wrapper.find('form').trigger('submit')

    const [[body]] = wrapper.emitted('submit') as unknown as [[Record<string, unknown>]]
    expect(body).toMatchObject({ shipping_type_id: null })
  })

  it('offers loading the address from the contact only when there is one', async () => {
    const contact = {
      first_name: 'Jan',
      last_name: 'Novák',
      city: 'Praha',
      state: 'CZ',
    } as ContactPersonSchema
    expect(
      mountDialog(emptyShippingForm()).find('[data-testid="shipping-load-contact"]').exists(),
    ).toBe(false)

    const wrapper = mountDialog(
      formWith({ shipping_type: type, address: { ...emptyAddress(), city: 'Brno' } }),
      { contact },
    )
    await wrapper.get('[data-testid="shipping-load-contact"]').trigger('click')

    const [updated] = wrapper.emitted('update:modelValue')!.at(-1) as [ShippingForm]
    expect(updated.address).toMatchObject({ name: 'Jan Novák', city: 'Praha' })
    expect(updated.shipping_type).toEqual(type)
  })

  it('loading from the contact seeds the contact set when it is separate', async () => {
    const contact = { first_name: 'Jan', last_name: 'Novák', city: 'Praha' } as ContactPersonSchema
    const wrapper = mountDialog(
      formWith({
        has_separate_contact: true,
        address: { ...emptyAddress(), city: 'Work site' },
      }),
      { contact },
    )

    await wrapper.get('[data-testid="shipping-load-contact"]').trigger('click')

    const [updated] = wrapper.emitted('update:modelValue')!.at(-1) as [ShippingForm]
    expect(updated.contact).toMatchObject({ name: 'Jan Novák', city: 'Praha' })
    expect(updated.address.city).toBe('Work site')
  })

  it('shows the delivery section only when the toggle is on', () => {
    expect(
      mountDialog(emptyShippingForm()).find('[data-testid="shipping-delivery-section"]').exists(),
    ).toBe(false)
    expect(
      mountDialog(formWith({ has_separate_contact: true }))
        .find('[data-testid="shipping-delivery-section"]')
        .exists(),
    ).toBe(true)
  })

  it('toggling on keeps the address as contact and opens an empty delivery set', async () => {
    const wrapper = mountDialog(
      formWith({ address: { ...emptyAddress(), city: 'Brno', name: 'Office' } }),
    )

    await wrapper.get('[data-testid="shipping-separate-toggle"]').setValue(true)

    const [updated] = wrapper.emitted('update:modelValue')!.at(-1) as [ShippingForm]
    expect(updated.has_separate_contact).toBe(true)
    expect(updated.contact).toMatchObject({ city: 'Brno', name: 'Office' })
    expect(updated.address).toEqual(emptyAddress())
  })

  it('toggling off keeps the contact as the single address', async () => {
    const wrapper = mountDialog(
      formWith({
        has_separate_contact: true,
        contact: { ...emptyAddress(), city: 'Brno' },
        address: { ...emptyAddress(), city: 'Work site' },
      }),
    )

    await wrapper.get('[data-testid="shipping-separate-toggle"]').setValue(false)

    const [updated] = wrapper.emitted('update:modelValue')!.at(-1) as [ShippingForm]
    expect(updated.has_separate_contact).toBe(false)
    expect(updated.address.city).toBe('Brno')
    expect(updated.contact).toEqual(emptyAddress())
  })

  it('submits the contact set only with the toggle on', async () => {
    const contact = { ...emptyAddress(), city: 'Brno' }
    const on = mountDialog(formWith({ has_separate_contact: true, contact }))
    const off = mountDialog(formWith({ has_separate_contact: false, contact }))
    await on.find('form').trigger('submit')
    await off.find('form').trigger('submit')

    const [[onBody]] = on.emitted('submit') as unknown as [[Record<string, unknown>]]
    const [[offBody]] = off.emitted('submit') as unknown as [[Record<string, unknown>]]
    expect(onBody).toMatchObject({ has_separate_contact: true, contact_city: 'Brno' })
    expect(offBody).toMatchObject({ has_separate_contact: false, contact_city: '' })
  })
})
