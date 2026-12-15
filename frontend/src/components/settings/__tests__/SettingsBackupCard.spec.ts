import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import SettingsBackupCard from '@/components/settings/SettingsBackupCard.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  exportSettings: vi.fn(),
  previewImport: vi.fn(),
  importSettings: vi.fn(),
}))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesSettingsBackupExportSettings: mocks.exportSettings,
  warehouseApiRoutesSettingsBackupPreviewSettingsImport: mocks.previewImport,
  warehouseApiRoutesSettingsBackupImportSettings: mocks.importSettings,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    // a failed response has no data
    onResponse: (response: { data?: unknown }) => response.data,
  }),
}))

const mountComponent = () =>
  mount(SettingsBackupCard, {
    global: {
      stubs: {
        QCard: { template: '<div><slot /></div>' },
        QDialog: { props: ['modelValue'], template: '<div v-if="modelValue"><slot /></div>' },
        QBtn: {
          props: ['label'],
          emits: ['click'],
          template: '<button @click="$emit(\'click\')">{{ label }}</button>',
        },
        QFile: {
          emits: ['update:modelValue'],
          methods: {
            pick() {
              this.$emit('update:modelValue', new File(['{}'], 'settings.json'))
            },
          },
          template: '<div @click="pick" />',
        },
      },
    },
  })

const summary = (warnings: string[] = []) => ({
  data: {
    data: {
      sections: [{ key: 'norms', created: 2, updated: 1, unchanged: 5 }],
      warnings,
    },
  },
})

describe('SettingsBackupCard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
  })

  it('exports the settings as a downloaded json file', async () => {
    mocks.exportSettings.mockResolvedValue({ data: { data: { format_version: 1, sections: {} } } })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = mountComponent()

    await wrapper.find('[data-test="backup-export"]').trigger('click')
    await flushPromises()

    expect(mocks.exportSettings).toHaveBeenCalled()
    expect(click).toHaveBeenCalled()
    expect(URL.createObjectURL).toHaveBeenCalledWith(expect.any(Blob))
  })

  it('previews the picked file first and imports nothing yet', async () => {
    mocks.previewImport.mockResolvedValue(summary(['Unknown section ignored']))
    const wrapper = mountComponent()

    await wrapper.find('[data-test="backup-file"]').trigger('click')
    await flushPromises()

    expect(mocks.previewImport).toHaveBeenCalledWith({ body: { file: expect.any(File) } })
    expect(mocks.importSettings).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="backup-summary"]').text()).toContain('norms')
    expect(wrapper.find('[data-test="warnings"]').text()).toContain('Unknown section')
  })

  it('applies the import only after confirmation', async () => {
    mocks.previewImport.mockResolvedValue(summary())
    mocks.importSettings.mockResolvedValue(summary())
    const wrapper = mountComponent()
    await wrapper.find('[data-test="backup-file"]').trigger('click')
    await flushPromises()

    await wrapper.find('[data-test="backup-confirm"]').trigger('click')
    await flushPromises()

    expect(mocks.importSettings).toHaveBeenCalledWith({ body: { file: expect.any(File) } })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    expect(wrapper.find('[data-test="backup-summary"]').exists()).toBe(false)
  })

  it('cancel closes the dialog without importing', async () => {
    mocks.previewImport.mockResolvedValue(summary())
    const wrapper = mountComponent()
    await wrapper.find('[data-test="backup-file"]').trigger('click')
    await flushPromises()

    await wrapper.find('[data-test="backup-cancel"]').trigger('click')

    expect(mocks.importSettings).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="backup-summary"]').exists()).toBe(false)
  })

  it('a rejected file shows no dialog', async () => {
    mocks.previewImport.mockResolvedValue({ error: 'bad' })
    const wrapper = mountComponent()

    await wrapper.find('[data-test="backup-file"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="backup-summary"]').exists()).toBe(false)
    expect(mocks.importSettings).not.toHaveBeenCalled()
  })

  it('a failed import keeps the dialog open', async () => {
    mocks.previewImport.mockResolvedValue(summary())
    mocks.importSettings.mockResolvedValue({ error: 'bad' })
    const wrapper = mountComponent()
    await wrapper.find('[data-test="backup-file"]').trigger('click')
    await flushPromises()

    await wrapper.find('[data-test="backup-confirm"]').trigger('click')
    await flushPromises()

    expect(mocks.notify).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="backup-summary"]').exists()).toBe(true)
  })
})
