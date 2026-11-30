import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import PrintersStatusCheckSetting from '@/components/settings/PrintersStatusCheckSetting.vue'

const mocks = vi.hoisted(() => ({ get: vi.fn(), update: vi.fn(), notify: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesPrintersGetPrintersSettings: mocks.get,
  warehouseApiRoutesPrintersUpdatePrintersSettings: mocks.update,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

const stubs = {
  QCard: { template: '<div><slot /></div>' },
  QToggle: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input type="checkbox" data-test="toggle" :checked="modelValue" @change="$emit(\'update:modelValue\', !modelValue)" />',
  },
  QInput: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input data-test="minutes" :value="modelValue" @input="$emit(\'update:modelValue\', Number($event.target.value))" />',
  },
  QBtn: {
    props: ['label', 'disable'],
    emits: ['click'],
    template:
      '<button data-test="save" :disabled="disable" @click="$emit(\'click\')">{{ label }}</button>',
  },
}

describe('PrintersStatusCheckSetting', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((m) => m.mockReset())
    mocks.get.mockResolvedValue({
      data: { data: { status_check_enabled: true, status_check_interval_minutes: 5 } },
    })
  })

  it('loads the interval and keeps save disabled until something changes', async () => {
    const wrapper = mount(PrintersStatusCheckSetting, { global: { stubs } })
    await flushPromises()

    expect((wrapper.get('[data-test="minutes"]').element as HTMLInputElement).value).toBe('5')
    expect(wrapper.get('[data-test="save"]').attributes('disabled')).toBeDefined()
  })

  it('saves the changed interval', async () => {
    mocks.update.mockResolvedValue({
      data: { data: { status_check_enabled: true, status_check_interval_minutes: 15 } },
    })
    const wrapper = mount(PrintersStatusCheckSetting, { global: { stubs } })
    await flushPromises()

    await wrapper.get('[data-test="minutes"]').setValue('15')
    await wrapper.get('[data-test="save"]').trigger('click')
    await flushPromises()

    expect(mocks.update).toHaveBeenCalledWith({
      body: { status_check_enabled: true, status_check_interval_minutes: 15 },
    })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it.each([0, -3])('refuses to save an invalid interval (%s)', async (minutes) => {
    const wrapper = mount(PrintersStatusCheckSetting, { global: { stubs } })
    await flushPromises()

    await wrapper.get('[data-test="minutes"]').setValue(String(minutes))

    expect(wrapper.get('[data-test="save"]').attributes('disabled')).toBeDefined()
  })
})
