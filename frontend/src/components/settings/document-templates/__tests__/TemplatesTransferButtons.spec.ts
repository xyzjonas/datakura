import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import TemplatesTransferButtons from '../TemplatesTransferButtons.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  exportAll: vi.fn(),
  importAll: vi.fn(),
  previewImport: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesDocumentTemplatesExportDocumentTemplates: mocks.exportAll,
  warehouseApiRoutesDocumentTemplatesImportDocumentTemplates: mocks.importAll,
  warehouseApiRoutesDocumentTemplatesPreviewDocumentTemplatesImport: mocks.previewImport,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({
    notify: mocks.notify,
  }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown; error?: unknown }) =>
      response.error ? undefined : response.data,
  }),
}))

const mountButtons = () =>
  mount(TemplatesTransferButtons, {
    global: {
      stubs: {
        TemplatesImportDialog: {
          name: 'TemplatesImportDialog',
          props: ['modelValue', 'targets', 'fileName', 'loading'],
          emits: ['confirm'],
          template:
            '<div v-if="modelValue" data-test="dialog">{{ targets.length }} {{ fileName }}</div>',
        },
        QBtn: {
          emits: ['click'],
          template: '<button @click="$emit(\'click\')" />',
        },
      },
    },
  })

const pickFile = async (wrapper: ReturnType<typeof mountButtons>, files: File[]) => {
  const input = wrapper.find<HTMLInputElement>('[data-test="import-file"]')
  Object.defineProperty(input.element, 'files', { value: files, configurable: true })
  await input.trigger('change')
}

describe('TemplatesTransferButtons', () => {
  const zip = new File(['zip'], 'templates.zip', { type: 'application/zip' })

  beforeEach(() => {
    vi.clearAllMocks()
    URL.createObjectURL = vi.fn(() => 'blob:zip')
    URL.revokeObjectURL = vi.fn()
  })

  describe('export', () => {
    it('downloads the zip', async () => {
      mocks.exportAll.mockResolvedValue({ data: new Blob(['zip']) })
      const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
      const wrapper = mountButtons()

      await wrapper.find('[data-test="export-all"]').trigger('click')
      await flushPromises()

      expect(click).toHaveBeenCalledOnce()
      expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:zip')
      expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    })

    it('does not download anything when the API fails', async () => {
      mocks.exportAll.mockResolvedValue({ error: { detail: 'boom' } })
      const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
      const wrapper = mountButtons()

      await wrapper.find('[data-test="export-all"]').trigger('click')
      await flushPromises()

      expect(click).not.toHaveBeenCalled()
    })
  })

  describe('import', () => {
    const targets = [{ target: 'offer', label: 'Nabídka', is_default: false }]

    beforeEach(() => {
      mocks.previewImport.mockResolvedValue({ data: { data: targets } })
      mocks.importAll.mockResolvedValue({ data: { data: targets } })
    })

    it('shows the confirmation dialog with the archive content, importing nothing yet', async () => {
      const wrapper = mountButtons()

      await pickFile(wrapper, [zip])
      await flushPromises()

      expect(mocks.previewImport).toHaveBeenCalledWith({ body: { file: zip } })
      expect(wrapper.find('[data-test="dialog"]').text()).toBe('1 templates.zip')
      expect(mocks.importAll).not.toHaveBeenCalled()
    })

    it('imports the confirmed file, reports it and asks for a reload', async () => {
      const wrapper = mountButtons()
      await pickFile(wrapper, [zip])
      await flushPromises()

      wrapper.findComponent({ name: 'TemplatesImportDialog' }).vm.$emit('confirm')
      await flushPromises()

      expect(mocks.importAll).toHaveBeenCalledWith({ body: { file: zip } })
      expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
      expect(wrapper.emitted('imported')).toHaveLength(1)
      expect(wrapper.find('[data-test="dialog"]').exists()).toBe(false)
    })

    it('ignores an empty file selection', async () => {
      const wrapper = mountButtons()

      await pickFile(wrapper, [])
      await flushPromises()

      expect(mocks.previewImport).not.toHaveBeenCalled()
      expect(wrapper.find('[data-test="dialog"]').exists()).toBe(false)
    })

    it('shows no dialog when the archive is rejected', async () => {
      mocks.previewImport.mockResolvedValue({ error: { detail: 'invalid' } })
      const wrapper = mountButtons()

      await pickFile(wrapper, [zip])
      await flushPromises()

      expect(wrapper.find('[data-test="dialog"]').exists()).toBe(false)
      expect(mocks.importAll).not.toHaveBeenCalled()
    })

    it('keeps the dialog open and does not report success when the import fails', async () => {
      mocks.importAll.mockResolvedValue({ error: { detail: 'boom' } })
      const wrapper = mountButtons()
      await pickFile(wrapper, [zip])
      await flushPromises()

      wrapper.findComponent({ name: 'TemplatesImportDialog' }).vm.$emit('confirm')
      await flushPromises()

      expect(wrapper.find('[data-test="dialog"]').exists()).toBe(true)
      expect(mocks.notify).not.toHaveBeenCalled()
      expect(wrapper.emitted('imported')).toBeUndefined()
    })
  })
})
