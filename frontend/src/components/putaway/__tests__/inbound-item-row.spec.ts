import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { InboundWarehouseOrderItemSchema } from '@/client'
import InboundWarehouseItemEditableRow from '../InboundWarehouseItemEditableRow.vue'

installQuasarPlugin()

const item = (patch: Record<string, unknown> = {}, product: Record<string, unknown> = {}) =>
  ({
    id: 1,
    amount: '2',
    unit_of_measure: 'ks',
    pending: true,
    tracking_level: 'FUNGIBLE',
    package: null,
    batch_barcode: null,
    certification: null,
    origin_country: null,
    outbound_order_code: null,
    warehouse_item_id: null,
    product: {
      name: 'Matice',
      code: 'P1',
      unit_weight: 1,
      customs_declaration_group: '7318',
      ...product,
    },
    ...patch,
  }) as unknown as InboundWarehouseOrderItemSchema

const mountRow = (
  props: { item: InboundWarehouseOrderItemSchema; allowMove?: boolean; readonly?: boolean },
) =>
  mount(InboundWarehouseItemEditableRow, {
    props: { index: 0, ...props },
    global: {
      stubs: {
        RouterLink: { template: '<a><slot /></a>' },
        DocumentActionsMenu: {
          template: '<div data-test="menu"><slot /><hr /><slot name="danger" /></div>',
        },
        ProductCustomsWeightDialog: true,
        InboundWarehouseOrderTrackDialog: true,
        InboundWarehouseOrderRemoveItemDialog: true,
        ConfirmDialog: true,
        LocationSelectionDialog: true,
        OffloadItemToChildOrderDialog: true,
        WarehouseItemAmountBadge: true,
        TrackingLevelBadge: true,
        CountryBadge: true,
        IndexRectangle: true,
        WarehouseItemLink: true,
      },
    },
  })

const primary = (w: ReturnType<typeof mountRow>) => w.find('[data-test="primary-btn"]')

describe('InboundWarehouseItemEditableRow actions', () => {
  it.each([
    ['fungible', { tracking_level: 'FUNGIBLE' }, false, 'Evidovat'],
    ['fungible with move', { tracking_level: 'FUNGIBLE' }, true, 'Evidovat'],
    ['tracked with move', { tracking_level: 'PACKAGE' }, true, 'Naskladnit'],
  ])('primary CTA for %s item', (_n, patch, allowMove, label) => {
    const w = mountRow({ item: item(patch), allowMove })
    expect(primary(w).text()).toContain(label)
  })

  it('has no primary CTA for tracked item without move', () => {
    const w = mountRow({ item: item({ tracking_level: 'PACKAGE' }) })
    expect(primary(w).exists()).toBe(false)
    expect(w.find('[data-test="menu"]').exists()).toBe(true)
  })

  it.each([
    ['fungible', 'FUNGIBLE', false],
    ['tracked', 'PACKAGE', true],
  ])('menu dissolve entry for %s item: %s', (_n, level, hasDissolve) => {
    const w = mountRow({ item: item({ tracking_level: level }) })
    expect(w.find('[data-test="dissolve-btn"]').exists()).toBe(hasDissolve)
    expect(w.find('[data-test="correction-btn"]').exists()).toBe(true)
    expect(w.find('[data-test="offload-btn"]').exists()).toBe(true)
  })

  it('puts dobropis last, after the divider', () => {
    const w = mountRow({ item: item() })
    const html = w.find('[data-test="menu"]').html()
    expect(html.indexOf('<hr')).toBeLessThan(html.indexOf('Dobropis'))
    expect(html.indexOf('Korekce')).toBeLessThan(html.indexOf('<hr'))
  })

  it.each([
    ['done fungible', { pending: false, tracking_level: 'FUNGIBLE' }],
    ['done tracked', { pending: false, tracking_level: 'PACKAGE' }],
  ])('readonly %s item hides menu and never offers Evidovat', (_n, patch) => {
    const w = mountRow({ item: item(patch), readonly: true })
    expect(primary(w).exists()).toBe(false)
    expect(w.find('[data-test="menu"]').exists()).toBe(false)
    expect(w.find('[data-test="correction-btn"]').exists()).toBe(false)
  })

  it('readonly without move renders no action group', () => {
    const w = mountRow({ item: item(), readonly: true })
    expect(primary(w).exists()).toBe(false)
    expect(w.find('[data-test="menu"]').exists()).toBe(false)
  })

  it('opens the correction dialog from the menu', async () => {
    const w = mountRow({ item: item() })
    await w.find('[data-test="correction-btn"]').trigger('click')
    expect(w.findComponent({ name: 'ProductCustomsWeightDialog' }).props('show')).toBe(true)
  })
})

describe('InboundWarehouseItemEditableRow pills', () => {
  it.each([
    ['weight missing', { unit_weight: 0 }, { weight: true, customs: false }],
    ['customs missing', { customs_declaration_group: null }, { weight: false, customs: true }],
    [
      'both missing',
      { unit_weight: 0, customs_declaration_group: null },
      { weight: true, customs: true },
    ],
    ['all fine', {}, { weight: false, customs: false }],
  ])('%s', (_n, product, expected) => {
    const w = mountRow({ item: item({}, product) })
    expect(w.find('[data-test="missing-weight"]').exists()).toBe(expected.weight)
    expect(w.find('[data-test="missing-customs"]').exists()).toBe(expected.customs)
  })

  it('marks correction red when weight is missing', () => {
    const w = mountRow({ item: item({}, { unit_weight: 0 }) })
    expect(w.find('[data-test="correction-btn"]').classes()).toContain('text-negative')
  })
})
