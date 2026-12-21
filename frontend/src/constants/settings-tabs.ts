/** Keys of the Settings view tabs (`/settings?tab=...`). */
export const SETTINGS_TABS = [
  'app',
  'currency',
  'location',
  'packaging',
  'products',
  'customers',
  'discounts',
  'payments',
  'shipping',
  'printers',
  'snapshots',
  'documents',
  'labels',
  'email',
  'email-templates',
  'import',
  'backups',
  'danger',
  'users',
  'account',
] as const

export type SettingsTab = (typeof SETTINGS_TABS)[number]

/** Tabs visible only to superusers. */
export const SUPERUSER_SETTINGS_TABS: ReadonlySet<string> = new Set([
  'users',
  'documents',
  'labels',
  'email',
  'email-templates',
  'danger',
])
