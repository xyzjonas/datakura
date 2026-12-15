import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, ref, Suspense } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import PrintRecordMenu from '@/components/PrintRecordMenu.vue'
import WarehouseOutboundOrderView from '@/views/WarehouseOutboundOrderView.vue'

const mocks = vi.hoisted(() => ({ getOrder: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrder: mocks.getOrder,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response }),
}))

vi.mock('@/composables/use-app-settings', () => ({
  useAppSettings: () => ({ scannerMode: ref(false) }),
}))

const passthrough = { template: '<div><slot /></div>' }
const empty = { template: '<div />' }

const mountView = async (sourceIds: (number | null)[]) => {
  mocks.getOrder.mockResolvedValue({
    data: {
      code: 'V202600001',
      state: 'pending',
      order: { code: 'OP202600001' },
      order_items: sourceIds.map((id, i) => ({
        id: i,
        pending: true,
        changed: '2026-01-01T00:00:00Z',
        source_order_item_id: id,
      })),
    },
  })
  const wrapper = mount(
    defineComponent({
      render: () => h(Suspense, () => h(WarehouseOutboundOrderView, { code: 'V202600001' })),
    }),
    {
      global: {
        stubs: {
          QBtn: passthrough,
          QBreadcrumbs: passthrough,
          QBreadcrumbsEl: passthrough,
          QTooltip: empty,
          DocumentHeaderActions: { template: '<div><slot name="print" /></div>' },
          PrintRecordMenu: {
            props: ['recordCode', 'documents'],
            template: '<div data-test="print-menu" />',
          },
          DocumentActionsMenu: empty,
          DeliveryNoteEmailDialog: empty,
          ForegroundPanel: passthrough,
          CustomerCard: passthrough,
          LinkedEntitiesCard: passthrough,
          OrderProgress: empty,
          OutboundPickingActions: empty,
          OutboundWarehouseOrderItemsList: empty,
          OutboundWarehouseOrderStateBadge: empty,
          AuditLogDialog: empty,
          MobileOutboundOrderDetail: empty,
          CopyToClipBoardButton: empty,
        },
      },
    },
  )
  await flushPromises()
  return wrapper
}

describe('WarehouseOutboundOrderView print menu', () => {
  beforeEach(() => vi.clearAllMocks())

  it('offers the issue note and the delivery note of the parent order', async () => {
    const wrapper = await mountView([10, 11])

    const menu = wrapper.getComponent(PrintRecordMenu)
    expect(menu.props('recordCode')).toBe('V202600001')
    expect(menu.props('documents')).toEqual([
      { target: 'issue_note', label: 'Výdejka' },
      { target: 'delivery_note', label: 'Dodací list', recordCode: 'OP202600001' },
    ])
  })

  it.each([[[null]], [[]]])(
    'offers only the issue note without a parent order (%j)',
    async (ids) => {
      const wrapper = await mountView(ids)

      const menu = wrapper.getComponent(PrintRecordMenu)
      expect(menu.props('documents')).toEqual([{ target: 'issue_note', label: 'Výdejka' }])
    },
  )
})
