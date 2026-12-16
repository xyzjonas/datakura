import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import DefaultDeliveryDaysSetting from '@/components/settings/DefaultDeliveryDaysSetting.vue'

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
  mount(DefaultDeliveryDaysSetting, {
    global: {
      stubs: {
        QCard: { template: '<div><slot /></div>' },
        QInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template:
            '<input :value="modelValue" @input="$emit(\'update:modelValue\', Number($event.target.value))" />',
        },
        QBtn: {
          props: ['label', 'disable'],
          emits: ['click'],
          template: '<button :disabled="disable" @click="$emit(\'click\')">{{ label }}</button>',
        },
      },
    },
  })

describe('DefaultDeliveryDaysSetting', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getSettings.mockResolvedValue({ data: { data: { default_delivery_days: 3 } } })
  })

  it('loads the stored value and keeps save disabled until it changes', async () => {
    const wrapper = mountComponent()
    await flushPromises()

    expect((wrapper.find('input').element as HTMLInputElement).value).toBe('3')
    expect(wrapper.find('button').attributes('disabled')).toBeDefined()
  })

  it('saves the changed value', async () => {
    mocks.updateSettings.mockResolvedValue({ data: { data: { default_delivery_days: 4 } } })
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('input').setValue('4')
    await wrapper.find('button').trigger('click')
    await flushPromises()

    expect(mocks.updateSettings).toHaveBeenCalledWith({ body: { default_delivery_days: 4 } })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    expect(wrapper.find('button').attributes('disabled')).toBeDefined()
  })

  it.each(['-1', '1.5'])('does not allow saving the invalid value %s', async (value) => {
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.find('input').setValue(value)

    expect(wrapper.find('button').attributes('disabled')).toBeDefined()
  })
})
