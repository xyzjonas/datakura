import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import ProductBasePriceRecalculationDialog from '../ProductBasePriceRecalculationDialog.vue'

const mocks = vi.hoisted(() => ({ loadPreview: vi.fn(), start: vi.fn(), reset: vi.fn() }))
const job = vi.hoisted(() => ({
  preview: { value: null as unknown },
  status: { value: null as unknown },
  running: { value: false },
}))

vi.mock('@/composables/use-product-base-price-job', () => ({
  useProductBasePriceJob: () => ({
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
      '<input data-test="coefficient" :value="modelValue" @input="$emit(\'update:modelValue\', Number($event.target.value))" />',
  },
  QBtn: {
    props: ['disable'],
    emits: ['click'],
    template: '<button :disabled="disable" @click="$emit(\'click\')"><slot /></button>',
  },
  ProductBasePriceResult: { props: ['result'], template: '<div data-test="result" />' },
}

const PREVIEW = {
  count: 12,
  coefficient: 1.5,
  example: { code: 'A', name: 'A', purchase_price: 10, old_base_price: 11, new_base_price: 15 },
}

const mountDialog = (modelValue = true) =>
  mount(ProductBasePriceRecalculationDialog, {
    props: { modelValue, filters: { search_term: 'bolt' } },
    global: { stubs, directives: { closePopup: {} } },
  })

describe('ProductBasePriceRecalculationDialog', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.loadPreview.mockResolvedValue(PREVIEW)
    job.preview = ref(PREVIEW) as never
    job.status = ref(null) as never
    job.running = ref(false) as never
  })

  it('prefills the configured coefficient and shows the count and example', async () => {
    const wrapper = mountDialog(false)

    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(mocks.loadPreview).toHaveBeenCalledWith({ search_term: 'bolt' })
    expect((wrapper.find('[data-test="coefficient"]').element as HTMLInputElement).value).toBe(
      '1.5',
    )
    expect(wrapper.find('[data-test="count"]').text()).toBe('(12)')
    expect(wrapper.find('[data-test="example"]').text()).toContain('15')
  })

  it('starts the job with the filters and the coefficient', async () => {
    const wrapper = mountDialog(false)
    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    await wrapper.find('[data-test="start"]').trigger('click')

    expect(mocks.start).toHaveBeenCalledWith({ search_term: 'bolt' }, 1.5)
  })

  it.each([
    ['no matching product', { ...PREVIEW, count: 0 }, 1.5],
    ['no preview yet', null, 1.5],
    ['no coefficient', PREVIEW, null],
  ])('cannot start with %s', async (_name, preview, coefficient) => {
    mocks.loadPreview.mockResolvedValue(coefficient === null ? null : preview)
    job.preview = ref(preview) as never
    const wrapper = mountDialog(false)

    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
  })

  it.each([0, -1, 1000.5])('rejects the out of range coefficient %f', async (value) => {
    const wrapper = mountDialog(false)
    await wrapper.setProps({ modelValue: true })
    await flushPromises()

    await wrapper.find('[data-test="coefficient"]').setValue(String(value))

    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
  })

  it('shows the result of a finished job, tells the list to refresh and blocks a rerun', async () => {
    const wrapper = mountDialog()
    job.status.value = { job_id: 'j', state: 'succeeded', percent: 100, result: { updated: 1 } }
    await flushPromises()

    expect(wrapper.find('[data-test="result"]').exists()).toBe(true)
    expect(wrapper.emitted('recalculated')).toHaveLength(1)
    expect(wrapper.find('[data-test="start"]').attributes('disabled')).toBeDefined()
  })

  it('shows the error of a failed job', async () => {
    const wrapper = mountDialog()
    job.status.value = { job_id: 'j', state: 'failed', error: 'boom' }
    await flushPromises()

    expect(wrapper.find('[data-test="error"]').text()).toBe('boom')
    expect(wrapper.emitted('recalculated')).toBeUndefined()
  })

  it('resets the job state when closed', async () => {
    const wrapper = mountDialog()

    await wrapper.setProps({ modelValue: false })

    expect(mocks.reset).toHaveBeenCalled()
  })
})
