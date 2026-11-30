import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import TemplatesTransferButtons from '../TemplatesTransferButtons.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  confirm: vi.fn(),
  exportAll: vi.fn(),
  importAll: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesDocumentTemplatesExportDocumentTemplates: mocks.exportAll,
  warehouseApiRoutesDocumentTemplatesImportDocumentTemplates: mocks.importAll,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({
    notify: mocks.notify,
    dialog: () => ({ onOk: (fn: () => void) => mocks.confirm.mockImplementation(fn) }),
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
    // drops the confirm callback of the previous test
    mocks.confirm.mockReset()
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
    it('uploads the picked file after a confirmation and reports it', async () => {
      mocks.importAll.mockResolvedValue({ data: { data: [] } })
      const wrapper = mountButtons()

      await pickFile(wrapper, [zip])
      expect(mocks.importAll).not.toHaveBeenCalled()
      mocks.confirm()
      await flushPromises()

      expect(mocks.importAll).toHaveBeenCalledWith({ body: { file: zip } })
      expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
      expect(wrapper.emitted('imported')).toHaveLength(1)
    })

    it('ignores an empty file selection', async () => {
      const wrapper = mountButtons()

      await pickFile(wrapper, [])
      mocks.confirm()
      await flushPromises()

      expect(mocks.importAll).not.toHaveBeenCalled()
    })

    it('does not report success nor reload when the API rejects the archive', async () => {
      mocks.importAll.mockResolvedValue({ error: { detail: 'invalid' } })
      const wrapper = mountButtons()

      await pickFile(wrapper, [zip])
      mocks.confirm()
      await flushPromises()

      expect(mocks.notify).not.toHaveBeenCalled()
      expect(wrapper.emitted('imported')).toBeUndefined()
    })
  })
})
