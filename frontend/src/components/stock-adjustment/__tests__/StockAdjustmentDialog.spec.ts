import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import StockAdjustmentDialog from '../StockAdjustmentDialog.vue'
import { adjustmentDelta } from '@/composables/use-stock-adjustment'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({ create: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesStockAdjustmentsCreateStockAdjustment: mocks.create,
  warehouseApiRoutesStockAdjustmentsGetStockAdjustmentPermission: vi.fn(),
}))

const mountDialog = async () => {
  const w = mount(StockAdjustmentDialog, {
    props: { modelValue: false, itemId: 4, currentAmount: 10, unit: 'ks' },
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })
  await w.setProps({ modelValue: true })
  await nextTick()
  return w
}

beforeEach(() => vi.resetAllMocks())

describe('adjustmentDelta', () => {
  it.each([
    [7, 10, -3],
    [12.5, 10, 2.5],
    [0, 10, -10],
    [0.3, 0.1, 0.2],
    [10, 10, 0],
  ])('counted %s vs current %s = %s', (counted, current, expected) => {
    expect(adjustmentDelta(counted, current)).toBe(expected)
  })
})

describe('StockAdjustmentDialog', () => {
  it('submits the delta and reports a pending result', async () => {
    mocks.create.mockResolvedValue({
      response: { ok: true },
      data: { data: { id: 1, status: 'pending' } },
    })
    const w = await mountDialog()

    await w.find('input[data-test="counted-input"]').setValue(8)
    await w.find('textarea[data-test="note-input"]').setValue('recount')
    expect(w.find('[data-test="delta"]').text()).toContain('-2')
    await w.find('[data-test="adjust-submit"]').trigger('click')
    await flushPromises()

    expect(mocks.create).toHaveBeenCalledWith({
      body: { item_id: 4, delta: '-2', note: 'recount' },
    })
    expect(w.text()).toContain('čeká na schválení')
    expect(w.emitted('saved')).toHaveLength(1)
  })

  it('does not submit an unchanged amount', async () => {
    const w = await mountDialog()

    expect(w.find('[data-test="adjust-submit"]').attributes('disabled')).toBeDefined()
    await w.find('[data-test="adjust-submit"]').trigger('click')
    expect(mocks.create).not.toHaveBeenCalled()
  })

  it('shows the backend error', async () => {
    mocks.create.mockResolvedValue({
      response: { ok: false },
      error: { error: { exception: 'Below the reserved amount' } },
    })
    const w = await mountDialog()

    await w.find('input[data-test="counted-input"]').setValue(1)
    await w.find('[data-test="adjust-submit"]').trigger('click')
    await flushPromises()

    expect(w.text()).toContain('Below the reserved amount')
    expect(w.emitted('saved')).toBeUndefined()
  })
})
