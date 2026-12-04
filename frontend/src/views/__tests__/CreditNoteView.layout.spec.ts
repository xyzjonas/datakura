import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import CreditNoteView from '@/views/CreditNoteView.vue'

const mocks = vi.hoisted(() => ({
  getCreditNote: vi.fn(),
  transition: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesCreditNotesGetCreditNote: mocks.getCreditNote,
  warehouseApiRoutesCreditNotesGetCreditNotePdf: vi.fn(),
  warehouseApiRoutesCreditNotesTransitionCreditNote: mocks.transition,
  warehouseApiRoutesCreditNotesUpdateCreditNote: vi.fn(),
  warehouseApiRoutesCreditNotesUpdateCreditNoteItems: vi.fn(),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response }),
}))

vi.mock('@/composables/use-print', () => ({ usePrint: () => ({ printRecord: vi.fn() }) }))

vi.mock('quasar', async (importOriginal) => {
  const actual = await importOriginal<typeof import('quasar')>()
  return { ...actual, useQuasar: () => ({ notify: vi.fn() }) }
})

const passthrough = { template: '<div><slot /></div>' }

const mountView = async (state: string, direction: 'issued' | 'received' = 'issued') => {
  mocks.getCreditNote.mockResolvedValue({
    data: {
      code: 'DV202600001',
      state,
      reason: 'Broken',
      note: null,
      confirmed_date: null,
      items: [],
      order: { currency: 'CZK', customer: { name: 'C' }, supplier: { name: 'S' } },
    },
  })
  const wrapper = mount(CreditNoteView, {
    props: { code: 'DV202600001', direction },
    global: {
      stubs: {
        QBtn: {
          template: '<button v-bind="$attrs" @click="$emit(\'click\')"><slot /></button>',
        },
        QBreadcrumbs: passthrough,
        QBreadcrumbsEl: passthrough,
        QTooltip: { template: '<span />' },
        ForegroundPanel: passthrough,
        CustomerCard: passthrough,
        LinkedEntitiesCard: passthrough,
        CreditNoteHeaderCard: passthrough,
        CreditNoteItemsTable: passthrough,
        CreditNoteTransitionDialog: { template: '<div />' },
        AuditLogDialog: { template: '<div />' },
        GenericStateBadge: { template: '<span data-test="state-badge" />' },
        PrintDropdownButton: { template: '<div />' },
        WorkflowActionBar: passthrough,
        DocumentActionsMenu: { template: '<div><slot name="danger" /></div>' },
        DocumentMenuItem: { template: '<button v-bind="$attrs" @click="$emit(\'click\')" />' },
      },
    },
  })
  await flushPromises()
  return wrapper
}

describe('CreditNoteView layout', () => {
  beforeEach(() => vi.clearAllMocks())

  it('puts the history button next to the breadcrumbs, not among the actions', async () => {
    const wrapper = await mountView('waiting_for_confirmation')

    const history = wrapper.get('[data-test="credit-note-history-button"]')
    const title = wrapper.get('[data-test="credit-note-title-row"]')
    expect(title.find('[data-test="credit-note-history-button"]').exists()).toBe(false)
    expect(history.element.parentElement?.className).toContain('justify-between')
  })

  it.each([
    ['issued', 'DV202600001'],
    ['received', 'DV202600001'],
  ] as const)('renders code, badge and actions in the title row (%s)', async (direction, code) => {
    const wrapper = await mountView('confirmed', direction)

    const title = wrapper.get('[data-test="credit-note-title-row"]')
    expect(title.text()).toContain(code)
    expect(title.find('[data-test="state-badge"]').exists()).toBe(true)
    expect(title.find('[data-test="document-header-actions"]').exists()).toBe(true)
  })

  it.each([
    ['waiting_for_confirmation', true],
    ['confirmed', false],
    ['rejected', false],
  ])('state %s: reject/confirm available = %s', async (state, available) => {
    const wrapper = await mountView(state)

    expect(wrapper.find('[data-test="reject-button"]').exists()).toBe(available)
    expect(wrapper.find('[data-test="confirm-button"]').exists()).toBe(available)
  })

  it('shows 404 when the note is missing', async () => {
    mocks.getCreditNote.mockResolvedValue({ data: undefined })
    const wrapper = mount(CreditNoteView, {
      props: { code: 'X', direction: 'issued' },
      global: {
        stubs: {
          ForegroundPanel: passthrough,
          WorkflowActionBar: passthrough,
          CreditNoteTransitionDialog: { template: '<div />' },
          AuditLogDialog: { template: '<div />' },
        },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('DOBROPIS NENALEZEN')
  })
})
