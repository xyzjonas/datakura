import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { OutboundWarehouseOrderSchema } from '@/client'
import MobileQuickSellPanel from '../MobileQuickSellPanel.vue'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const { findCode, close, addAndPick, quickSell } = vi.hoisted(() => ({
  findCode: vi.fn(),
  close: vi.fn(),
  addAndPick: vi.fn(),
  quickSell: { error: null as unknown as { value: string | null } },
}))

vi.mock('@/client', () => ({ warehouseApiRoutesWarehouseFindCode: findCode }))
vi.mock('@/composables/use-quick-sell', () => ({
  useQuickSell: () => {
    quickSell.error = ref<string | null>(null)
    return { loading: ref(false), error: quickSell.error, close, addAndPick }
  },
}))

const makeOrder = (overrides: Partial<OutboundWarehouseOrderSchema> = {}) =>
  ({
    code: 'V1',
    state: 'started',
    is_quick: true,
    order: { code: 'OP1' },
    ...overrides,
  }) as unknown as OutboundWarehouseOrderSchema

const mountPanel = (order = makeOrder()) => mount(MobileQuickSellPanel, { props: { order } })

const scan = async (wrapper: ReturnType<typeof mountPanel>, code: string) => {
  await wrapper.get('input[data-test="scan-input"]').setValue(code)
  await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('MobileQuickSellPanel', () => {
  it.each([
    [{ is_quick: false }, false],
    [{ state: 'completed' }, false],
    [{ state: 'cancelled' }, false],
    [{ state: 'pending' }, true],
    [{ state: 'started' }, true],
  ])('%j -> panel shown: %s', (overrides, shown) => {
    const wrapper = mountPanel(makeOrder(overrides))
    expect(wrapper.find('[data-test="quick-sell-panel"]').exists()).toBe(shown)
  })

  it('scan of a warehouse item asks for an amount, add picks it and updates the order', async () => {
    findCode.mockResolvedValue({
      data: {
        data: {
          matches: [{ entity_type: 'warehouse_item', identifier: '7', code: 'W7', title: 'Šroub' }],
        },
      },
    })
    addAndPick.mockResolvedValue(makeOrder({ code: 'V1', state: 'started' }))
    const wrapper = mountPanel()

    await scan(wrapper, 'W7')
    expect(wrapper.get('[data-test="quick-sell-scanned"]').text()).toBe('Šroub')
    await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
    await flushPromises()

    expect(addAndPick).toHaveBeenCalledWith('V1', 7, 1)
    expect(wrapper.emitted('update:order')).toHaveLength(1)
    expect(wrapper.find('[data-test="quick-sell-scanned"]').exists()).toBe(false)
  })

  it('shows a scanned code that is not a warehouse item inline', async () => {
    findCode.mockResolvedValue({
      data: { data: { matches: [{ entity_type: 'customer', code: 'ASF' }] } },
    })
    const wrapper = mountPanel()

    await scan(wrapper, 'ASF')

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain('není skladová položka')
    expect(addAndPick).not.toHaveBeenCalled()
  })

  it('keeps the scanned item when adding fails, error stays inline', async () => {
    findCode.mockResolvedValue({
      data: { data: { matches: [{ entity_type: 'warehouse_item', identifier: '7', code: 'W7' }] } },
    })
    addAndPick.mockImplementation(async () => {
      quickSell.error.value = 'Na položce je volných jen 1 ks'
      return undefined
    })
    const wrapper = mountPanel()

    await scan(wrapper, 'W7')
    await wrapper.get('[data-test="quick-sell-add"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="quick-sell-scanned"]').exists()).toBe(true)
    expect(wrapper.get('[data-test="quick-sell-error"]').text()).toBe(
      'Na položce je volných jen 1 ks',
    )
  })

  it.each([
    [true, 1],
    [false, 0],
  ])('close succeeded=%s emits closed %s time(s)', async (succeeded, emitted) => {
    close.mockResolvedValue(succeeded)
    const wrapper = mountPanel()

    await wrapper.get('[data-test="quick-sell-close"]').trigger('click')
    await flushPromises()

    expect(close).toHaveBeenCalledWith('OP1')
    expect(wrapper.emitted('closed') ?? []).toHaveLength(emitted)
  })
})
