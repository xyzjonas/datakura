import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AppLogoImage from '../AppLogoImage.vue'
import { useCompanyLogo } from '@/composables/use-company-logo'

const mocks = vi.hoisted(() => ({ getSettings: vi.fn() }))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesSettingsGetGlobalSettings: mocks.getSettings,
}))

const settingsWith = (logoUrl: string | null) => ({ data: { data: { logo_url: logoUrl } } })

const mountComponent = () =>
  mount(AppLogoImage, { slots: { default: '<span data-test="default-mark">SKLAD</span>' } })

describe('AppLogoImage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    const { logoUrl, loaded } = useCompanyLogo()
    logoUrl.value = null
    loaded.value = false
  })

  it('renders nothing until the settings request resolves (no flicker)', async () => {
    mocks.getSettings.mockReturnValue(new Promise(() => {}))
    const wrapper = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="app-logo-image"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="default-mark"]').exists()).toBe(false)
  })

  it('shows the company logo', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/a.png'))
    const wrapper = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="app-logo-image"]').attributes('src')).toBe('/media/logo/a.png')
    expect(wrapper.find('[data-test="default-mark"]').exists()).toBe(false)
  })

  it.each([
    ['no logo uploaded', () => Promise.resolve(settingsWith(null))],
    ['a failed request', () => Promise.reject(new Error('offline'))],
    ['an error response', () => Promise.resolve({ error: 'forbidden' })],
  ])('falls back to the default with %s', async (_name, result) => {
    mocks.getSettings.mockImplementation(result)
    const wrapper = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="app-logo-image"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="default-mark"]').exists()).toBe(true)
  })

  it('falls back to the default when the image is broken, and retries on a new logo', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/gone.png'))
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('[data-test="app-logo-image"]').trigger('error')
    expect(wrapper.find('[data-test="default-mark"]').exists()).toBe(true)

    useCompanyLogo().logoUrl.value = '/media/logo/new.png'
    await flushPromises()
    expect(wrapper.find('[data-test="app-logo-image"]').attributes('src')).toBe(
      '/media/logo/new.png',
    )
  })

  it('reacts live when the logo is removed', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/a.png'))
    const wrapper = mountComponent()
    await flushPromises()

    useCompanyLogo().logoUrl.value = null
    await flushPromises()

    expect(wrapper.find('[data-test="app-logo-image"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="default-mark"]').exists()).toBe(true)
  })

  it('loads the settings only once for several instances', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/a.png'))
    mountComponent()
    await flushPromises()
    mountComponent()
    await flushPromises()

    expect(mocks.getSettings).toHaveBeenCalledTimes(1)
  })
})
