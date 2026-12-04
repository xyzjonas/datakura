import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AutoPrintGoodsReceiptSetting from '@/components/settings/AutoPrintGoodsReceiptSetting.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesSettingsGetGlobalSettings: mocks.getSettings,
  warehouseApiRoutesSettingsUpdateGlobalSettings: mocks.updateSettings,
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
  mount(AutoPrintGoodsReceiptSetting, {
    global: {
      stubs: {
        QCard: { template: '<div><slot /></div>' },
        QToggle: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
        },
      },
    },
  })

describe('AutoPrintGoodsReceiptSetting', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it.each([true, false])('loads the stored value (%s)', async (stored) => {
    mocks.getSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: stored } } })
    const wrapper = mountComponent()
    await flushPromises()

    expect((wrapper.find('input').element as HTMLInputElement).checked).toBe(stored)
  })

  it('saves the toggled value', async () => {
    mocks.getSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: false } } })
    mocks.updateSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: true } } })
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('input').setValue(true)
    await flushPromises()

    expect(mocks.updateSettings).toHaveBeenCalledWith({ body: { auto_print_goods_receipt: true } })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it('reverts the toggle when saving fails', async () => {
    mocks.getSettings.mockResolvedValue({ data: { data: { auto_print_goods_receipt: false } } })
    mocks.updateSettings.mockResolvedValue({ data: undefined })
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('input').setValue(true)
    await flushPromises()

    expect((wrapper.find('input').element as HTMLInputElement).checked).toBe(false)
    expect(mocks.notify).not.toHaveBeenCalled()
  })
})
