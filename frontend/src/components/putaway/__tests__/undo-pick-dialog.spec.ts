import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderItemSchema } from '@/client'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const { unassign, previewFn, onResponse } = vi.hoisted(() => ({
  unassign: vi.fn(),
  previewFn: vi.fn(),
  onResponse: vi.fn((r: unknown) => r),
}))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesWarehouseUnassignOutboundWarehouseOrderItem: unassign,
  warehouseApiRoutesWarehousePreviewUnassignOutboundWarehouseOrderItem: previewFn,
}))
vi.mock('@/composables/use-api', () => ({ useApi: () => ({ onResponse }) }))

import UndoPickDialog from '../UndoPickDialog.vue'

const item = { id: 7, product: { name: 'Produkt', code: 'P1' } } as OutboundWarehouseOrderItemSchema

const mountIt = () =>
  mount(UndoPickDialog, {
    props: { warehouseOrderCode: 'V-1', item, show: true },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        QCard: { template: '<div><slot /></div>' },
        UndoPickLocationWarningDialog: {
          props: ['locationCode', 'show'],
          emits: ['hide'],
          template:
            '<div v-if="show" data-test="warning"><span>{{ locationCode }}</span><button data-test="ack" @click="$emit(\'hide\')" /></div>',
        },
      },
    },
  })

const result = (fallback: boolean) => ({
  data: { order: { code: 'V-1' }, restored_location_code: 'A-1', location_fallback: fallback },
})

beforeEach(() => {
  vi.clearAllMocks()
  onResponse.mockImplementation((r: unknown) => r)
  previewFn.mockResolvedValue({ data: { location_code: 'B-2', location_fallback: false } })
})

const confirm = async (w: ReturnType<typeof mountIt>) => {
  await flushPromises()
  await w.get('[data-test="undo-pick-confirm"]').trigger('click')
  await flushPromises()
}

describe('UndoPickDialog', () => {
  it('shows the target location before confirming', async () => {
    const w = mountIt()
    await flushPromises()

    expect(previewFn).toHaveBeenCalledWith({ path: { code: 'V-1', item_id: 7 } })
    expect(w.get('[data-test="undo-pick-location"]').text()).toBe('B-2')
    expect(w.find('[data-test="undo-pick-fallback"]').exists()).toBe(false)
    expect(unassign).not.toHaveBeenCalled()
  })

  it('warns up front when the original location is gone', async () => {
    previewFn.mockResolvedValue({ data: { location_code: 'P-1', location_fallback: true } })
    const w = mountIt()
    await flushPromises()

    expect(w.get('[data-test="undo-pick-location"]').text()).toBe('P-1')
    expect(w.find('[data-test="undo-pick-fallback"]').exists()).toBe(true)
  })

  it('shows no location when the preview fails', async () => {
    previewFn.mockResolvedValue({ error: 'x' })
    onResponse.mockReturnValue(undefined)
    const w = mountIt()
    await flushPromises()

    expect(w.find('[data-test="undo-pick-location"]').exists()).toBe(false)
  })

  it('calls the unassign endpoint and emits the updated order', async () => {
    unassign.mockResolvedValue(result(false))
    const w = mountIt()
    await confirm(w)

    expect(unassign).toHaveBeenCalledWith({ path: { code: 'V-1', item_id: 7 } })
    expect(w.emitted('updated')?.[0]).toEqual([{ code: 'V-1' }])
    expect(w.find('[data-test="warning"]').exists()).toBe(false)
    expect(w.emitted('update:show')?.[0]).toEqual([false])
  })

  it('shows the warning and holds the update back until it is acknowledged', async () => {
    unassign.mockResolvedValue(result(true))
    const w = mountIt()
    await confirm(w)

    expect(w.get('[data-test="warning"]').text()).toContain('A-1')
    expect(w.emitted('updated')).toBeUndefined()

    await w.get('[data-test="ack"]').trigger('click')
    expect(w.emitted('updated')?.[0]).toEqual([{ code: 'V-1' }])
  })

  it('emits nothing and stays open when the request fails', async () => {
    unassign.mockResolvedValue({ error: 'x' })
    onResponse.mockReturnValue(undefined)
    const w = mountIt()
    await confirm(w)

    expect(w.emitted('updated')).toBeUndefined()
    expect(w.emitted('update:show')).toBeUndefined()
  })
})
