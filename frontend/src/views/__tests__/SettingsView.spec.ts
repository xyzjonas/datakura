import { beforeEach, describe, it, expect, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ref } from 'vue'
import { Quasar, Ripple } from 'quasar'

import SettingsView from '@/views/SettingsView.vue'

vi.mock('@/composables/use-auth', () => ({
  useAuth: () => ({ user: ref({ is_superuser: false }) }),
}))

vi.mock('@/components/ReleaseNotesDialog.vue', () => ({
  default: { name: 'ReleaseNotesDialog', template: '<div />' },
}))

vi.mock('@/components/settings/AppSettingsTab.vue', () => ({
  default: { name: 'AppSettingsTab', template: '<div data-test="tab" />' },
}))

const STORAGE_KEY = 'settings-nav-collapsed'

const QItemStub = {
  template: '<div class="q-item"><slot /></div>',
}

const mountView = async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/settings', component: SettingsView }],
  })
  router.push('/settings')
  await router.isReady()
  const wrapper = mount(SettingsView, {
    global: {
      plugins: [router, [Quasar, { directives: { Ripple } }]],
      stubs: {
        QBtn: { template: '<button><slot /></button>' },
        QList: { template: '<div><slot /></div>' },
        QItem: QItemStub,
        QItemSection: { template: '<div class="q-item-section"><slot /></div>' },
        QIcon: true,
        QTooltip: true,
      },
    },
  })
  await flushPromises()
  return wrapper
}

describe('SettingsView navigation panel', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('is expanded by default and shows labels', async () => {
    const wrapper = await mountView()
    expect(wrapper.text()).toContain('NASTAVENÍ')
    expect(wrapper.text()).toContain('Přizpůsobení')
  })

  it('collapses on toggle, hides labels and persists the state', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="settings-nav-toggle"]').trigger('click')

    expect(wrapper.text()).not.toContain('NASTAVENÍ')
    expect(wrapper.text()).not.toContain('Přizpůsobení')
    expect(wrapper.findAll('.q-item').length).toBeGreaterThan(0)
    expect(localStorage.getItem(STORAGE_KEY)).toBe('true')
  })

  it('expands again after a second toggle', async () => {
    const wrapper = await mountView()
    const toggle = wrapper.get('[data-testid="settings-nav-toggle"]')
    await toggle.trigger('click')
    await toggle.trigger('click')

    expect(wrapper.text()).toContain('Přizpůsobení')
    expect(localStorage.getItem(STORAGE_KEY)).toBe('false')
  })

  it('restores collapsed state from localStorage', async () => {
    localStorage.setItem(STORAGE_KEY, 'true')
    const wrapper = await mountView()
    expect(wrapper.text()).not.toContain('Přizpůsobení')
  })
})
