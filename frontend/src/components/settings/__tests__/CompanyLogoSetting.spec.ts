import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import CompanyLogoSetting from '@/components/settings/CompanyLogoSetting.vue'
import { useCompanyLogo } from '@/composables/use-company-logo'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  getSettings: vi.fn(),
  uploadLogo: vi.fn(),
  deleteLogo: vi.fn(),
}))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesSettingsGetGlobalSettings: mocks.getSettings,
  warehouseApiRoutesSettingsUploadLogo: mocks.uploadLogo,
  warehouseApiRoutesSettingsDeleteLogo: mocks.deleteLogo,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown }) => response.data,
  }),
}))

const mountComponent = () =>
  mount(CompanyLogoSetting, {
    global: {
      stubs: {
        QCard: { template: '<div><slot /></div>' },
        QFile: {
          emits: ['update:modelValue', 'rejected'],
          methods: {
            pick() {
              this.$emit('update:modelValue', new File(['x'], 'l.png'))
            },
          },
          template: '<div data-test="logo-file" @click="pick" @dblclick="$emit(\'rejected\')" />',
        },
        QBtn: {
          emits: ['click'],
          template: '<button data-test="logo-remove" @click="$emit(\'click\')" />',
        },
      },
    },
  })

const settingsWith = (logoUrl: string | null) => ({ data: { data: { logo_url: logoUrl } } })

describe('CompanyLogoSetting', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getSettings.mockResolvedValue(settingsWith(null))
  })

  it('shows a placeholder and no remove button without a logo', async () => {
    const wrapper = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="logo-empty"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="logo-preview"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="logo-remove"]').exists()).toBe(false)
  })

  it('shows the stored logo', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/a.png'))
    const wrapper = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="logo-preview"]').attributes('src')).toBe('/media/logo/a.png')
  })

  it('uploads the picked file and shows the returned logo', async () => {
    mocks.uploadLogo.mockResolvedValue(settingsWith('/media/logo/new.png'))
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('[data-test="logo-file"]').trigger('click')
    await flushPromises()

    expect(mocks.uploadLogo).toHaveBeenCalledWith({ body: { logo: expect.any(File) } })
    expect(wrapper.find('[data-test="logo-preview"]').attributes('src')).toBe('/media/logo/new.png')
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    // shared with the app header
    expect(useCompanyLogo().logoUrl.value).toBe('/media/logo/new.png')
  })

  it('keeps the current logo when the upload fails', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/a.png'))
    mocks.uploadLogo.mockResolvedValue({ error: 'nope' })
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('[data-test="logo-file"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="logo-preview"]').attributes('src')).toBe('/media/logo/a.png')
    expect(mocks.notify).not.toHaveBeenCalled()
  })

  it('removes the logo', async () => {
    mocks.getSettings.mockResolvedValue(settingsWith('/media/logo/a.png'))
    mocks.deleteLogo.mockResolvedValue(settingsWith(null))
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('[data-test="logo-remove"]').trigger('click')
    await flushPromises()

    expect(mocks.deleteLogo).toHaveBeenCalled()
    expect(wrapper.find('[data-test="logo-empty"]').exists()).toBe(true)
    expect(useCompanyLogo().logoUrl.value).toBeNull()
  })

  it('notifies about a too large file', async () => {
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('[data-test="logo-file"]').trigger('dblclick')

    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'negative' }))
    expect(mocks.uploadLogo).not.toHaveBeenCalled()
  })
})
