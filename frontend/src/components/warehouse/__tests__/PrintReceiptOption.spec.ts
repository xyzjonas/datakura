import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import PrintReceiptOption from '@/components/warehouse/PrintReceiptOption.vue'

const mocks = vi.hoisted(() => ({ getSettings: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesSettingsGetGlobalSettings: mocks.getSettings,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown }) => response.data,
  }),
}))

const mountComponent = (modelValue: boolean | null = null) => {
  const onUpdate = vi.fn()
  const wrapper = mount(PrintReceiptOption, {
    props: { modelValue, 'onUpdate:modelValue': onUpdate },
    global: {
      stubs: {
        QCheckbox: {
          props: ['modelValue', 'label'],
          emits: ['update:modelValue'],
          template:
            '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
        },
      },
    },
  })
  return { wrapper, onUpdate }
}

describe('PrintReceiptOption', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows a pre-checked override when the auto-print setting is on', async () => {
    mocks.getSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: true } } })
    const { wrapper, onUpdate } = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="print-receipt-option"]').exists()).toBe(true)
    expect(onUpdate).toHaveBeenCalledWith(true)
  })

  it('stays hidden and leaves the value untouched when the setting is off', async () => {
    mocks.getSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: false } } })
    const { wrapper, onUpdate } = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="print-receipt-option"]').exists()).toBe(false)
    expect(onUpdate).not.toHaveBeenCalled()
  })

  it('stays hidden when the settings could not be loaded', async () => {
    mocks.getSettings.mockResolvedValue({ data: undefined })
    const { wrapper, onUpdate } = mountComponent()
    await flushPromises()

    expect(wrapper.find('[data-test="print-receipt-option"]').exists()).toBe(false)
    expect(onUpdate).not.toHaveBeenCalled()
  })

  it('lets the user switch the print off', async () => {
    mocks.getSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: true } } })
    const { wrapper, onUpdate } = mountComponent(true)
    await flushPromises()

    await wrapper.find('input').setValue(false)

    expect(onUpdate).toHaveBeenLastCalledWith(false)
  })
})
