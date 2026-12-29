import { describe, expect, it } from 'vitest'
import type { BarcodeLookupResponse, WarehouseItemSchema } from '@/client'
import {
  classifyTransferScan,
  itemsAtLocation,
  otherLocations,
  validateTransferAmount,
} from '../transfer-flow'

const item = (over: Record<string, unknown> = {}) =>
  ({
    id: 1,
    amount: 10,
    unit_of_measure: 'ks',
    tracking_level: 'FUNGIBLE',
    product: { code: 'P1', name: 'Product' },
    location: { code: 'A-01' },
    ...over,
  }) as unknown as WarehouseItemSchema

const res = (over: Record<string, unknown>) => over as unknown as BarcodeLookupResponse

describe('classifyTransferScan', () => {
  it.each([
    ['null result', null],
    ['not found', res({ found: false })],
    ['item missing', res({ found: true, entity_type: 'warehouse_item' })],
    ['unknown entity', res({ found: true, entity_type: 'other' })],
  ])('%s is unknown', (_name, input) => {
    expect(classifyTransferScan(input).kind).toBe('unknown')
  })

  it.each(['SERIALIZED_PACKAGE', 'SERIALIZED_PIECE'])('%s item is unique', (tracking_level) => {
    const w = item({ tracking_level })
    expect(
      classifyTransferScan(res({ found: true, entity_type: 'warehouse_item', warehouse_item: w })),
    ).toEqual({ kind: 'unique', item: w })
  })

  it.each(['FUNGIBLE', 'BATCH'])('%s item is bulk', (tracking_level) => {
    const w = item({ tracking_level })
    const scan = classifyTransferScan(
      res({ found: true, entity_type: 'warehouse_item', warehouse_item: w }),
    )
    expect(scan.kind).toBe('bulk')
  })

  it('product is bulk with stock to be loaded', () => {
    const scan = classifyTransferScan(
      res({ found: true, entity_type: 'product', product: { code: 'P1', name: 'Product' } }),
    )
    expect(scan).toMatchObject({ kind: 'bulk', items: [] })
  })

  it('location is a location', () => {
    expect(classifyTransferScan(res({ found: true, entity_type: 'location' })).kind).toBe(
      'location',
    )
  })
})

describe('itemsAtLocation', () => {
  it('matches the code case-insensitively', () => {
    const items = [item(), item({ id: 2, location: { code: 'B-02' } })]
    expect(itemsAtLocation(items, ' a-01 ').map((i) => i.id)).toEqual([1])
    expect(itemsAtLocation(items, 'C-03')).toEqual([])
  })
})

describe('validateTransferAmount', () => {
  it.each([
    [null, 10, 'Zadejte množství'],
    [0, 10, 'Množství musí být kladné'],
    [-1, 10, 'Množství musí být kladné'],
    [10.5, 10, 'Maximálně 10'],
    [10, 10, null],
    [0.5, 10, null],
  ])('amount %s with max %s -> %s', (amount, max, expected) => {
    expect(validateTransferAmount(amount, max)).toBe(expected)
  })
})

describe('otherLocations', () => {
  const stock = [
    item({ id: 1, location: { code: 'B-02' }, amount: 3 }),
    item({ id: 2, location: { code: 'A-01' }, amount: 4, batch: { id: 7 } }),
    item({ id: 3, location: { code: 'A-01' }, amount: 6, batch: { id: 8 } }),
    item({ id: 4, location: null }),
  ]

  it.each([
    ['empty stock', [], {}, []],
    [
      'no filter: grouped per location, sorted, no-location ignored',
      stock,
      {},
      ['A-01:10', 'B-02:3'],
    ],
    ['excluded source (case-insensitive)', stock, { excludeLocationCode: 'a-01' }, ['B-02:3']],
    ['batch filter', stock, { batchId: 7 }, ['A-01:4']],
    ['only the source holds it', [stock[1]], { excludeLocationCode: 'A-01' }, []],
  ])('%s', (_n, items, opts, expected) => {
    const rows = otherLocations(items as WarehouseItemSchema[], opts)
    expect(rows.map((r) => `${r.code}:${r.amount}`)).toEqual(expected)
  })
})
