import { shallowMount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import AppSettingsTab from '@/components/settings/AppSettingsTab.vue'
import SettingsBackupCard from '@/components/settings/SettingsBackupCard.vue'

vi.mock('@/client', () => ({}))
vi.mock('@/composables/use-dark-mode', () => ({
  useDarkmode: () => ({ isDark: { value: false } }),
}))

for (const name of [
  'MinimumItemValueSetting',
  'MinimumProfitSetting',
  'SellingPriceCoefficientSetting',
  'CompanyLogoSetting',
  'CodeSequenceSetting',
  'DashboardLayoutSetting',
]) {
  vi.mock(`@/components/settings/${name}.vue`, () => ({ default: { template: '<div />' } }))
}

const auth = vi.hoisted(() => ({ superuser: false }))
vi.mock('@/composables/use-auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ user: ref({ is_superuser: auth.superuser }) }) }
})
vi.mock('@/composables/use-app-settings', () => ({
  useAppSettings: () => ({ scannerMode: { value: false } }),
}))

describe('AppSettingsTab', () => {
  it('no longer hosts the printer settings (they live in the printers tab)', () => {
    const wrapper = shallowMount(AppSettingsTab, {
      global: {
        stubs: {
          QToggle: { template: '<div />' },
          QList: { template: '<div><slot /></div>' },
          QItem: { template: '<div><slot /></div>' },
          QItemSection: { template: '<div><slot /></div>' },
          QItemLabel: { template: '<div><slot /></div>' },
          QBadge: { template: '<span><slot /></span>' },
          QCard: { template: '<div><slot /></div>' },
        },
      },
    })

    expect(wrapper.text()).not.toContain('Výchozí tiskárna')
  })

  it.each([
    [true, true],
    [false, false],
  ])('backup card for superuser=%s: shown=%s', (superuser, shown) => {
    auth.superuser = superuser
    const wrapper = shallowMount(AppSettingsTab, {
      global: {
        stubs: {
          QToggle: { template: '<div />' },
          QList: { template: '<div><slot /></div>' },
          QItem: { template: '<div><slot /></div>' },
          QItemSection: { template: '<div><slot /></div>' },
          QItemLabel: { template: '<div><slot /></div>' },
          QBadge: { template: '<span><slot /></span>' },
          QCard: { template: '<div><slot /></div>' },
        },
      },
    })

    expect(wrapper.findComponent(SettingsBackupCard).exists()).toBe(shown)
    auth.superuser = false
  })
})
