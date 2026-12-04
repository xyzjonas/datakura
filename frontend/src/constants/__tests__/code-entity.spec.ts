import type { CodeEntityType, CodeMatchSchema } from '@/client'
import { describe, expect, it } from 'vitest'
import { CODE_ENTITIES, detailRoute, linkRoute } from '../code-entity'
import router from '@/router'

const match = (entity_type: CodeEntityType, identifier: string | null): CodeMatchSchema => ({
  entity_type,
  identifier,
  code: 'X',
})

describe('code entity routing', () => {
  it.each([
    ['warehouse_item', '42', 'warehouseItemDetail', { itemId: '42' }],
    ['batch', '5', 'batchDetail', { id: '5' }],
    ['product', 'P1', 'productDetail', { productCode: 'P1' }],
    ['customer', 'C1', 'customerDetail', { customerCode: 'C1' }],
    ['inbound_order', 'O1', 'inboundOrderDetail', { code: 'O1' }],
    ['outbound_order', 'O2', 'outboundOrderDetail', { code: 'O2' }],
    ['outbound_calculation', 'K1', 'outboundCalculationDetail', { code: 'K1' }],
    ['invoice', 'F1', 'invoiceDetail', { code: 'F1' }],
    ['credit_note_supplier', 'D1', 'creditNoteReceivedDetail', { code: 'D1' }],
    ['credit_note_customer', 'D2', 'creditNoteIssuedDetail', { code: 'D2' }],
    ['manufacturing_order', 'V1', 'manufacturingOrderDetail', { code: 'V1' }],
    ['warehouse_inbound_order', 'W1', 'warehouseInboundOrderDetail', { code: 'W1' }],
    ['warehouse_outbound_order', 'W2', 'warehouseOutboundOrderDetail', { code: 'W2' }],
  ] as const)('%s -> its detail page', (type, identifier, name, params) => {
    expect(detailRoute(match(type, identifier))).toEqual({ name, params })
  })

  it('every configured route name really exists in the router', () => {
    const names = router.getRoutes().map((r) => r.name)
    for (const { detail, listRouteName } of Object.values(CODE_ENTITIES)) {
      if (detail) expect(names).toContain(detail.routeName)
      if (listRouteName) expect(names).toContain(listRouteName)
    }
  })

  it('location has no page of its own, only a list', () => {
    expect(detailRoute(match('location', null))).toBeNull()
    expect(linkRoute(match('location', null))).toEqual({
      name: CODE_ENTITIES.location.listRouteName,
    })
  })

  it('an entity without identifier cannot be opened directly', () => {
    expect(detailRoute(match('product', null))).toBeNull()
    expect(detailRoute(match('product', ''))).toBeNull()
  })
})
