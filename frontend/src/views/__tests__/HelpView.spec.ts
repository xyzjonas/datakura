import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ref } from 'vue'
import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'

import HelpView from '@/views/HelpView.vue'
import { HELP_FLOWS } from '@/constants/help'

const isSuperuser = ref(false)
vi.mock('@/composables/use-auth', () => ({
  useAuth: () => ({
    user: ref({
      get is_superuser() {
        return isSuperuser.value
      },
    }),
  }),
}))

installQuasarPlugin()

const mountView = async (query = '') => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/help', name: 'help', component: HelpView },
      { path: '/settings', name: 'settings', component: { template: '<div />' } },
    ],
  })
  await router.push(`/help${query}`)
  await router.isReady()
  const wrapper = mount(HelpView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

const titles = (id: string) => HELP_FLOWS.find((f) => f.id === id)!.steps.map((s) => s.title)

describe('HelpView', () => {
  it.each([
    ['', 'inbound'],
    ['?flow=inbound', 'inbound'],
    ['?flow=outbound', 'outbound'],
    ['?flow=manufacturing', 'manufacturing'],
    ['?flow=nonsense', 'inbound'],
    ['?flow=', 'inbound'],
  ])('query "%s" shows the %s flow', async (query, expected) => {
    const { wrapper } = await mountView(query)
    const text = wrapper.text()
    for (const title of titles(expected)) expect(text).toContain(title)
    expect(wrapper.findAll('[data-test="help-step"]')).toHaveLength(
      HELP_FLOWS.find((f) => f.id === expected)!.steps.length,
    )
  })

  it('changing the dropdown updates the URL query', async () => {
    const { wrapper, router } = await mountView()
    const select = wrapper.findComponent({ name: 'QSelect' })
    select.vm.$emit('update:modelValue', 'outbound')
    await flushPromises()
    expect(router.currentRoute.value.query.flow).toBe('outbound')
    for (const title of titles('outbound')) expect(wrapper.text()).toContain(title)
  })

  it.each([
    [false, false],
    [true, true],
  ])('superuser=%s: superuser-only setting link visible=%s', async (superuser, visible) => {
    isSuperuser.value = superuser
    const { wrapper } = await mountView('?flow=inbound')
    expect(wrapper.find('[data-test="help-setting-email-templates"]').exists()).toBe(visible)
    // a regular tab is always linked
    expect(wrapper.find('[data-test="help-setting-app"]').exists()).toBe(true)
  })

  it('a setting link opens the right Settings tab', async () => {
    isSuperuser.value = false
    const { wrapper, router } = await mountView('?flow=inbound')
    await wrapper.find('[data-test="help-setting-app"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('settings')
    expect(router.currentRoute.value.query.tab).toBe('app')
  })
})
