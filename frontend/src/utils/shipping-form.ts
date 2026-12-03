import type {
  ContactPersonSchema,
  OutboundOrderShippingSchema,
  OutboundOrderShippingUpsertSchema,
  ShippingTypeSchema,
} from '@/client'
import { contactFullName } from '@/utils/contact-name'

export const SHIPPING_STATES = ['CZ', 'SK']

/** Editable shipping form; the type is the whole object so the select can show its name. */
export type ShippingForm = {
  shipping_type: ShippingTypeSchema | null
  package_number: string
  width: number | null
  height: number | null
  depth: number | null
  price: number | null
  price_with_vat: number | null
  /** the delivery address (the only one unless `has_separate_contact`) */
  address: ShippingAddress
  has_separate_contact: boolean
  /** optional contact / invoice set, sent only when `has_separate_contact` */
  contact: ShippingAddress
}

export type ShippingAddress = {
  name: string
  state: string
  city: string
  street: string
  postal_code: string
  email: string
  phone: string
}

export const emptyAddress = (): ShippingAddress => ({
  name: '',
  state: 'CZ',
  city: '',
  street: '',
  postal_code: '',
  email: '',
  phone: '',
})

export const emptyShippingForm = (): ShippingForm => ({
  shipping_type: null,
  package_number: '',
  width: null,
  height: null,
  depth: null,
  price: null,
  price_with_vat: null,
  address: emptyAddress(),
  has_separate_contact: false,
  contact: emptyAddress(),
})

/** Address as it is seeded from the contact person (mirrors the backend rewrite). */
export const addressFromContact = (
  contact: ContactPersonSchema | null | undefined,
): ShippingAddress | null =>
  contact
    ? {
        name: contactFullName(contact),
        state: contact.state ?? 'CZ',
        city: contact.city ?? '',
        street: contact.street ?? '',
        postal_code: contact.postal_code ?? '',
        email: contact.email ?? '',
        phone: contact.phone ?? '',
      }
    : null

export const shippingFormFromShipping = (shipping: OutboundOrderShippingSchema): ShippingForm => ({
  shipping_type: shipping.shipping_type ?? null,
  package_number: shipping.package_number ?? '',
  width: shipping.width ?? null,
  height: shipping.height ?? null,
  depth: shipping.depth ?? null,
  price: shipping.price ?? null,
  price_with_vat: shipping.price_with_vat ?? null,
  address: {
    name: shipping.name ?? '',
    state: shipping.state || 'CZ',
    city: shipping.city ?? '',
    street: shipping.street ?? '',
    postal_code: shipping.postal_code ?? '',
    email: shipping.email ?? '',
    phone: shipping.phone ?? '',
  },
  has_separate_contact: shipping.has_separate_contact ?? false,
  contact: {
    name: shipping.contact_name ?? '',
    state: shipping.contact_state || 'CZ',
    city: shipping.contact_city ?? '',
    street: shipping.contact_street ?? '',
    postal_code: shipping.contact_postal_code ?? '',
    email: shipping.contact_email ?? '',
    phone: shipping.contact_phone ?? '',
  },
})

// q-input may hand over '' (cleared) or a numeric string
const toNumberOrNull = (value: unknown): number | null => {
  if (value === null || value === undefined || value === '') {
    return null
  }
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

export const toShippingUpsertBody = (form: ShippingForm): OutboundOrderShippingUpsertSchema => {
  const { shipping_type, address, contact, has_separate_contact, ...rest } = form
  return {
    ...rest,
    ...address,
    has_separate_contact,
    // no stale data: the second set is only sent when it is in use
    contact_name: has_separate_contact ? contact.name : '',
    contact_state: has_separate_contact ? contact.state : 'CZ',
    contact_city: has_separate_contact ? contact.city : '',
    contact_street: has_separate_contact ? contact.street : '',
    contact_postal_code: has_separate_contact ? contact.postal_code : '',
    contact_email: has_separate_contact ? contact.email : '',
    contact_phone: has_separate_contact ? contact.phone : '',
    width: toNumberOrNull(rest.width),
    height: toNumberOrNull(rest.height),
    depth: toNumberOrNull(rest.depth),
    price: toNumberOrNull(rest.price),
    price_with_vat: toNumberOrNull(rest.price_with_vat),
    shipping_type_id: shipping_type?.id ?? null,
  }
}
