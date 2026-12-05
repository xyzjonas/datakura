import { describe, expect, it } from 'vitest'
import type { InboundWarehouseOrderSchema } from '@/client'
import { receiptGateOf } from '../label-gate'

describe('receiptGateOf', () => {
  it.each([
    { type: 'Manufacturing', gate: 'production_receipt' },
    { type: 'Purchase', gate: 'goods_receipt' },
    { type: 'Return', gate: 'goods_receipt' },
  ])('$type -> $gate', ({ type, gate }) => {
    expect(receiptGateOf({ order: { type } } as unknown as InboundWarehouseOrderSchema)).toBe(gate)
  })
})
