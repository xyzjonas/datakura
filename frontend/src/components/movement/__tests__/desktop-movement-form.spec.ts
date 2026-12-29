import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import DesktopMovementForm from '../DesktopMovementForm.vue'

const { infoMock } = vi.hoisted(() => ({ infoMock: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesProductGetProductWarehouseInfo: infoMock,
  warehouseApiRoutesWarehouseCreateMovement: vi.fn(),
  warehouseApiRoutesWarehouseGetWarehouseItem: vi.fn(),
}))

installQuasarPlugin()

const focusLocation = vi.fn()

const LocationStub = defineComponent({
  setup(_, { expose }) {
    expose({ focus: focusLocation })
    return () => h('div', { class: 'location-stub' })
  },
})

const ProductStub = defineComponent({
  emits: ['update:modelValue'],
  setup(_, { emit }) {
    return () =>
      h('button', { class: 'product-stub', onClick: () => emit('update:modelValue', 'P1') })
  },
})

const item = (id: number, tracking_level: string) => ({
  id,
  tracking_level,
  amount: 10,
  unit_of_measure: 'KS',
  location: { code: 'A1' },
})

const pickProduct = async (items: unknown[]) => {
  infoMock.mockResolvedValue({ data: { data: [{ locations: [{ items }] }] } })
  const wrapper = mount(DesktopMovementForm, {
    attachTo: document.body,
    global: {
      stubs: {
        WarehouseLocationSearchSelect: LocationStub,
        StockProductSearchSelect: ProductStub,
      },
    },
  })
  await wrapper.find('.product-stub').trigger('click')
  await flushPromises()
  return wrapper
}

describe('DesktopMovementForm other locations', () => {
  beforeEach(() => vi.clearAllMocks())

  it('shows other locations of the selected item, without its own', async () => {
    const wrapper = await pickProduct([
      item(1, 'FUNGIBLE'),
      { ...item(2, 'FUNGIBLE'), location: { code: 'B2' } },
    ])
    expect(wrapper.find('[data-test="other-locations"]').exists()).toBe(false)

    wrapper.findComponent({ name: 'QSelect' }).vm.$emit('update:modelValue', 1)
    await flushPromises()
    const rows = wrapper.findAll('[data-test="other-location-row"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('B2')
  })

  it('hides the list when the product has a single location', async () => {
    const wrapper = await pickProduct([item(1, 'FUNGIBLE')])
    expect(wrapper.find('[data-test="other-locations"]').exists()).toBe(false)
  })

  it('keeps the form usable when the preview lookup fails', async () => {
    const wrapper = await pickProduct([item(1, 'FUNGIBLE')])
    infoMock.mockRejectedValue(new Error('boom'))
    wrapper.findComponent({ name: 'QSelect' }).vm.$emit('update:modelValue', 1)
    await flushPromises()
    expect(wrapper.find('[data-test="other-locations"]').exists()).toBe(false)
    expect(wrapper.find('input[type="number"]').exists()).toBe(true)
  })
})

describe('DesktopMovementForm autofocus', () => {
  beforeEach(() => vi.clearAllMocks())

  it('focuses the destination location for a single serialized item', async () => {
    await pickProduct([item(1, 'SERIALIZED_PIECE')])
    expect(focusLocation).toHaveBeenCalledTimes(1)
  })

  it.each(['BATCH', 'FUNGIBLE'])(
    'focuses the amount input first for %s, then the location on Enter',
    async (level) => {
      const wrapper = await pickProduct([item(1, level)])
      expect(focusLocation).not.toHaveBeenCalled()
      const input = wrapper.find('input[type="number"]')
      expect(document.activeElement).toBe(input.element)

      await input.setValue('3')
      await input.trigger('keydown', { key: 'Enter' })
      expect(focusLocation).toHaveBeenCalledTimes(1)
    },
  )

  it('does not move focus while several items are available', async () => {
    await pickProduct([item(1, 'SERIALIZED_PIECE'), item(2, 'SERIALIZED_PIECE')])
    expect(focusLocation).not.toHaveBeenCalled()
  })
})
