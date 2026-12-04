import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import CreditNoteView from '@/views/CreditNoteView.vue'

const mocks = vi.hoisted(() => ({
  getCreditNote: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesCreditNotesGetCreditNote: mocks.getCreditNote,
  warehouseApiRoutesCreditNotesGetCreditNotePdf: vi.fn(),
  warehouseApiRoutesCreditNotesTransitionCreditNote: vi.fn(),
  warehouseApiRoutesCreditNotesUpdateCreditNote: vi.fn(),
  warehouseApiRoutesCreditNotesUpdateCreditNoteItems: vi.fn(),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printRecord: vi.fn() }),
}))

vi.mock('quasar', async (importOriginal) => {
  const actual = await importOriginal<typeof import('quasar')>()
  return { ...actual, useQuasar: () => ({ notify: vi.fn() }) }
})

const passthrough = { template: '<div><slot /></div>' }

const mountView = () =>
  mount(CreditNoteView, {
    props: { code: 'DP-1', direction: 'issued' },
    global: {
      stubs: {
        QBtn: { template: '<button><slot /></button>' },
        QBreadcrumbs: passthrough,
        QTooltip: true,
        QBreadcrumbsEl: passthrough,
        ForegroundPanel: passthrough,
        CreditNoteHeaderCard: true,
        CreditNoteItemsTable: true,
        CreditNoteTransitionDialog: true,
        CustomerCard: true,
        LinkedEntitiesCard: true,
        GenericStateBadge: true,
        PrintDropdownButton: true,
        DocumentActionsMenu: true,
        DocumentHeaderActions: passthrough,
        DocumentMenuItem: true,
        AuditLogDialog: true,
      },
    },
  })

describe('CreditNoteView workflow bar', () => {
  beforeEach(() => mocks.getCreditNote.mockReset())

  it.each([
    { state: 'waiting_for_confirmation', expected: true },
    { state: 'confirmed', expected: false },
    { state: 'rejected', expected: false },
  ])('bar visible=$expected in state $state, inside page root', async ({ state, expected }) => {
    mocks.getCreditNote.mockResolvedValue({
      data: { data: { code: 'DP-1', state, items: [], order: { currency: 'CZK' } } },
    })
    const wrapper = mountView()
    await flushPromises()

    const bar = wrapper.find('[data-test="workflow-bar"]')
    expect(bar.exists()).toBe(expected)
    if (expected) {
      expect(bar.element.parentElement?.classList.contains('flex-col')).toBe(true)
      expect(bar.element.parentElement?.classList.contains('pb-20')).toBe(true)
    } else {
      expect(wrapper.find('.pb-20').exists()).toBe(false)
    }
  })

  it('shows no bar when the credit note is not found', async () => {
    mocks.getCreditNote.mockResolvedValue({ data: { data: undefined } })
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('[data-test="workflow-bar"]').exists()).toBe(false)
  })
})
