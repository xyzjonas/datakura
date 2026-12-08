import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { OutboundWarehouseOrderItemSchema } from '@/client'
import OutboundWarehouseOrderItemRow from '../OutboundWarehouseOrderItemRow.vue'

installQuasarPlugin()

const auth = vi.hoisted(() => ({ superuser: false }))
vi.mock('@/composables/use-auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ user: ref({ is_superuser: auth.superuser }) }) }
})

const suggested = {
  id: 7,
  location: { warehouse_name: 'Sklad', code: 'AA-05' },
}

const mountIt = (overrides: Record<string, unknown>) =>
  mount(OutboundWarehouseOrderItemRow, {
    props: {
      index: 0,
      warehouseOrderCode: 'W1',
      item: {
        id: 1,
        amount: '2',
        unit_of_measure: 'ks',
        pending: true,
        unavailable: false,
        suggested_item: null,
        index: 0,
        product: { name: 'Matice', code: 'P1' },
        desired_package_type_name: null,
        desired_batch_code: null,
        required_origin_country: null,
        ...overrides,
      } as unknown as OutboundWarehouseOrderItemSchema,
    },
    global: {
      stubs: {
        RouterLink: { template: '<a><slot /></a>' },
        OutboundWarehousePickDialog: true,
        OffloadItemToChildOrderDialog: true,
        PrintItemLabelButton: { template: '<button data-test="print-label" />' },
        WarehouseItemTypeBadgeGroup: true,
        WarehouseItemLink: true,
        WarehouseItemAmountBadge: true,
        CountryBadge: true,
        IndexRectangle: true,
      },
    },
  })

describe('OutboundWarehouseOrderItemRow - picking itinerary', () => {
  beforeEach(() => {
    auth.superuser = false
  })

  it('shows the suggested location of a pending row', () => {
    const wrapper = mountIt({ suggested_item: suggested })

    expect(wrapper.find('[data-test="suggested-location"]').text()).toBe('Sklad / AA-05')
    expect(wrapper.find('[data-test="print-label"]').exists()).toBe(true)
  })

  it('flags unavailable rows in red without a suggestion', () => {
    const wrapper = mountIt({ unavailable: true })

    expect(wrapper.find('[data-test="unavailable"]').classes()).toContain('text-negative')
    expect(wrapper.find('[data-test="pick-suggestion"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="print-label"]').exists()).toBe(false)
  })

  it.each([
    { superuser: true, suggestion: true, visible: true },
    { superuser: false, suggestion: true, visible: false },
    { superuser: true, suggestion: false, visible: false },
  ])(
    'revoke button visible=$visible (superuser=$superuser, suggestion=$suggestion)',
    ({ superuser, suggestion, visible }) => {
      auth.superuser = superuser

      const wrapper = mountIt({ suggested_item: suggestion ? suggested : null })

      expect(wrapper.find('[data-test="revoke-reservation"]').exists()).toBe(visible)
    },
  )
})
