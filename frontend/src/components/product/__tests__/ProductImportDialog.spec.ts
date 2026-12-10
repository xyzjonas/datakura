import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import ProductImportDialog from '../ProductImportDialog.vue'

const mocks = vi.hoisted(() => ({ start: vi.fn(), reset: vi.fn() }))
const job = vi.hoisted(() => ({ status: { value: null as unknown }, running: { value: false } }))

vi.mock('@/composables/use-product-import-job', () => ({
  useProductImportJob: () => ({
    status: job.status,
    running: job.running,
    start: mocks.start,
    reset: mocks.reset,
  }),
}))

const stubs = {
  QDialog: { template: '<div><slot /></div>' },
  QCard: { template: '<div><slot /></div>' },
  QCardSection: { template: '<div><slot /></div>' },
  QCardActions: { template: '<div><slot /></div>' },
  QSpace: true,
  QLinearProgress: true,
  QBanner: { template: '<div data-test="error"><slot /></div>' },
  QFile: { props: ['modelValue'], template: '<input />' },
  QBtn: {
    props: ['disable'],
    emits: ['click'],
    template: '<button :disabled="disable" @click="$emit(\'click\')"><slot /></button>',
  },
  ProductImportResult: { props: ['result'], template: '<div data-test="result" />' },
}

const mountDialog = () =>
  mount(ProductImportDialog, {
    props: { modelValue: true },
    global: { stubs, directives: { closePopup: {} } },
  })

describe('ProductImportDialog', () => {
  beforeEach(() => {
    mocks.start.mockReset()
    mocks.reset.mockReset()
    job.status = ref(null) as never
    job.running = ref(false) as never
  })

  it('cannot start without a file', () => {
    const wrapper = mountDialog()

    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
  })

  it('shows the counts of a finished import and tells the list to refresh', async () => {
    const wrapper = mountDialog()
    job.status.value = { job_id: 'j', state: 'succeeded', percent: 100, result: { created: 1 } }
    await flushPromises()

    expect(wrapper.find('[data-test="result"]').exists()).toBe(true)
    expect(wrapper.emitted('imported')).toHaveLength(1)
  })

  it('shows the reason of a failed import', async () => {
    const wrapper = mountDialog()
    job.status.value = { job_id: 'j', state: 'failed', percent: 0, error: 'Not a valid .xlsx file' }
    await flushPromises()

    expect(wrapper.find('[data-test="error"]').text()).toBe('Not a valid .xlsx file')
    expect(wrapper.emitted('imported')).toBeUndefined()
  })

  it('forgets the job when it is closed', async () => {
    const wrapper = mountDialog()

    await wrapper.setProps({ modelValue: false })

    expect(mocks.reset).toHaveBeenCalled()
  })
})
