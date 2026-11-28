import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import SellingPriceCoefficientSetting from '@/components/settings/SellingPriceCoefficientSetting.vue'
import { useSellingPriceCoefficient } from '@/composables/use-selling-price-coefficient'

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
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

const mountComponent = () =>
  mount(SellingPriceCoefficientSetting, {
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

const saveButton = (wrapper: ReturnType<typeof mountComponent>) =>
  wrapper.findAll('button').find((b) => b.text() === 'uložit')!

describe('SellingPriceCoefficientSetting', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getSettings.mockResolvedValue({ data: { data: { selling_price_coefficient: 1.25 } } })
    mocks.updateSettings.mockImplementation(async ({ body }) => ({
      data: { data: { selling_price_coefficient: body.selling_price_coefficient } },
    }))
  })

  it('loads the stored coefficient, shares it app-wide and keeps save disabled', async () => {
    const wrapper = mountComponent()
    await flushPromises()

    expect((wrapper.get('input').element as HTMLInputElement).value).toBe('1.25')
    expect(wrapper.get('[data-test="coefficient-hint"]').text()).toContain('25 %')
    expect(saveButton(wrapper).attributes('disabled')).toBeDefined()
    expect(useSellingPriceCoefficient().sellingPriceCoefficient.value).toBe(1.25)
  })

  it('saves a changed coefficient and shares it app-wide', async () => {
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.get('input').setValue('1.4')
    await saveButton(wrapper).trigger('click')
    await flushPromises()

    expect(mocks.updateSettings).toHaveBeenCalledWith({
      body: { selling_price_coefficient: 1.4 },
    })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    expect(useSellingPriceCoefficient().sellingPriceCoefficient.value).toBe(1.4)
  })

  it('allows turning the suggestion off with 0', async () => {
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.get('input').setValue('0')
    await saveButton(wrapper).trigger('click')
    await flushPromises()

    expect(mocks.updateSettings).toHaveBeenCalledWith({ body: { selling_price_coefficient: 0 } })
    expect(useSellingPriceCoefficient().enabled.value).toBe(false)
  })

  it.each(['-1', '1000.5'])('refuses invalid coefficient %s', async (value) => {
    const wrapper = mountComponent()
    await flushPromises()

    await wrapper.get('input').setValue(value)

    expect(saveButton(wrapper).attributes('disabled')).toBeDefined()
  })
})
