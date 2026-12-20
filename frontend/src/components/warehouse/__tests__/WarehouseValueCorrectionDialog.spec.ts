import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import WarehouseValueCorrectionDialog from '../WarehouseValueCorrectionDialog.vue'

const mocks = vi.hoisted(() => ({ loadPreview: vi.fn(), start: vi.fn(), reset: vi.fn() }))
const job = vi.hoisted(() => ({
  preview: { value: null as unknown },
  status: { value: null as unknown },
  running: { value: false },
}))

vi.mock('@/composables/use-warehouse-value-correction-job', () => ({
  useWarehouseValueCorrectionJob: () => ({
    preview: job.preview,
    status: job.status,
    running: job.running,
    loadPreview: mocks.loadPreview,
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
  QBanner: { template: '<div><slot /></div>' },
  QInput: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input data-test="target" :value="modelValue" @input="$emit(\'update:modelValue\', Number($event.target.value))" />',
  },
  QBtn: {
    props: ['disable'],
    emits: ['click'],
    template: '<button :disabled="disable" @click="$emit(\'click\')"><slot /></button>',
  },
  WarehouseValueCorrectionPreview: { template: '<div data-test="preview" />' },
}

const PREVIEW = { target_value: '800.00', currency: 'CZK', products: [] }

const mountDialog = () =>
  mount(WarehouseValueCorrectionDialog, {
    props: { modelValue: true },
    global: { stubs, directives: { closePopup: {} } },
  })

const type = (wrapper: ReturnType<typeof mountDialog>, value: string) =>
  wrapper.find('[data-test="target"]').setValue(value)

describe('WarehouseValueCorrectionDialog', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset())
    job.preview = ref(null) as never
    job.status = ref(null) as never
    job.running = ref(false) as never
  })

  it('cannot preview nor start without a valid target', async () => {
    const wrapper = mountDialog()

    expect(wrapper.find('[data-test="preview-btn"]').attributes('disabled')).toBeDefined()
    await type(wrapper, '-5')
    expect(wrapper.find('[data-test="preview-btn"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
  })

  it('previews the typed target', async () => {
    const wrapper = mountDialog()

    await type(wrapper, '800')
    await wrapper.find('[data-test="preview-btn"]').trigger('click')

    expect(mocks.loadPreview).toHaveBeenCalledWith(800)
  })

  it('can start only with a preview of the typed target', async () => {
    const wrapper = mountDialog()
    await type(wrapper, '800')
    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()

    job.preview.value = PREVIEW
    await flushPromises()
    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeUndefined()

    await type(wrapper, '900') // another target than the previewed one
    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="preview"]').exists()).toBe(false)
  })

  it('starts the job with the target', async () => {
    const wrapper = mountDialog()
    await type(wrapper, '800')
    job.preview.value = PREVIEW
    await flushPromises()

    await wrapper.find('[data-test="start"]').trigger('click')

    expect(mocks.start).toHaveBeenCalledWith(800)
  })

  it('shows the result, tells to refresh and blocks a rerun', async () => {
    const wrapper = mountDialog()
    await type(wrapper, '800')
    job.preview.value = PREVIEW
    job.status.value = {
      job_id: 'j',
      state: 'succeeded',
      percent: 100,
      result: {
        currency: 'CZK',
        value_before: '1000.00',
        value_after: '800.00',
        residual: '0.00',
        updated: 3,
        skipped: 0,
        failed: 0,
      },
    }
    await flushPromises()

    expect(wrapper.find('[data-test="result"]').text()).toContain('Upraveno: 3')
    expect(wrapper.emitted('corrected')).toHaveLength(1)
    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
  })

  it('shows the failure of the job', async () => {
    const wrapper = mountDialog()
    job.status.value = { job_id: 'j', state: 'failed', error: 'boom' }
    await flushPromises()

    expect(wrapper.find('[data-test="error"]').text()).toBe('boom')
    expect(wrapper.emitted('corrected')).toBeUndefined()
  })

  it('resets the job state when closed', async () => {
    const wrapper = mountDialog()

    await wrapper.setProps({ modelValue: false })

    expect(mocks.reset).toHaveBeenCalled()
  })
})
