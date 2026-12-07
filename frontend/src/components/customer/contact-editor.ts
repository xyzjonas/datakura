import type { ContactPersonCreateOrUpdateSchema } from '@/client'

type Contact = ContactPersonCreateOrUpdateSchema & { id?: number }

/** Contact with all text fields normalised to strings, as the contact form expects. */
export type ContactEditor = { [K in Exclude<keyof Contact, 'id'>]-?: NonNullable<Contact[K]> } & {
  id?: number
}

export const mapContactToEditor = (c: Contact): ContactEditor => ({
  id: c.id,
  title_pre: c.title_pre || '',
  first_name: c.first_name || '',
  middle_name: c.middle_name || '',
  last_name: c.last_name || '',
  title_post: c.title_post || '',
  email: c.email || '',
  phone: c.phone || '',
  birth_date: c.birth_date || '',
  street: c.street || '',
  city: c.city || '',
  postal_code: c.postal_code || '',
  state: c.state || '',
  profile_picture_url: c.profile_picture_url || '',
  is_deleted: c.is_deleted || false,
  note: c.note || '',
})
