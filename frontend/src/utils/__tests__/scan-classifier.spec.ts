import { describe, expect, it } from 'vitest'
import type { BarcodeLookupResponse, TrackingLevel, WarehouseItemSchema } from '@/client'
import {
  classifyPickScan,
  groupByLocation,
  isSerialized,
  sameCode,
  locationMatchesCode,
} from '../scan-classifier'

const item = (
  overrides: Partial<{
    id: number
    product: string
    level: TrackingLevel
    amount: number
    location: string | null
  }> = {},
) =>
  ({
    id: overrides.id ?? 1,
    product: { code: overrides.product ?? 'P1', name: 'Product' },
    tracking_level: overrides.level ?? 'FUNGIBLE',
    amount: overrides.amount ?? 5,
    unit_of_measure: 'ks',
    location:
      overrides.location === null
        ? null
        : { code: overrides.location ?? 'A-1', warehouse_name: 'Main' },
  }) as unknown as WarehouseItemSchema

const lookup = (partial: Partial<BarcodeLookupResponse>): BarcodeLookupResponse =>
  ({ found: true, ...partial }) as BarcodeLookupResponse

describe('classifyPickScan', () => {
  it.each([
    ['no response', null],
    ['not found', lookup({ found: false })],
    ['unknown entity type', lookup({ entity_type: 'whatever' })],
    ['warehouse item entity without item', lookup({ entity_type: 'warehouse_item' })],
  ])('%s is unknown', (_name, result) => {
    expect(classifyPickScan(result, 'P1')).toEqual({ kind: 'unknown' })
  })

  it('flags an item of another product as wrong', () => {
    const result = lookup({
      entity_type: 'warehouse_item',
      warehouse_item: item({ product: 'OTHER' }),
    })
    expect(classifyPickScan(result, 'P1')).toEqual({ kind: 'wrong-product' })
  })

  it.each<TrackingLevel>(['SERIALIZED_PACKAGE', 'SERIALIZED_PIECE'])(
    'a %s item of the right product is confirmed right away',
    (level) => {
      const scanned = item({ level })
      const result = lookup({ entity_type: 'warehouse_item', warehouse_item: scanned })
      expect(classifyPickScan(result, 'P1')).toEqual({ kind: 'serialized', item: scanned })
    },
  )

  it.each<TrackingLevel>(['FUNGIBLE', 'BATCH'])(
    'a %s item needs a location and an amount',
    (level) => {
      const result = lookup({
        entity_type: 'warehouse_item',
        warehouse_item: item({ level }),
      })
      expect(classifyPickScan(result, 'P1')).toEqual({ kind: 'bulk' })
    },
  )

  it('the product barcode is bulk, another product is wrong', () => {
    const product = (code: string) =>
      lookup({ entity_type: 'product', product: { code } as BarcodeLookupResponse['product'] })
    expect(classifyPickScan(product('P1'), 'P1')).toEqual({ kind: 'bulk' })
    expect(classifyPickScan(product('P2'), 'P1')).toEqual({ kind: 'wrong-product' })
  })

  it('a batch is bulk only when it holds the requested product', () => {
    const batch = (items: WarehouseItemSchema[]) =>
      lookup({ entity_type: 'batch', matching_items: items })
    expect(classifyPickScan(batch([item()]), 'P1')).toEqual({ kind: 'bulk' })
    expect(classifyPickScan(batch([item({ product: 'P2' })]), 'P1')).toEqual({
      kind: 'wrong-product',
    })
    expect(classifyPickScan(batch([]), 'P1')).toEqual({ kind: 'wrong-product' })
  })

  it('a scanned location is reported as such', () => {
    expect(classifyPickScan(lookup({ entity_type: 'location' }), 'P1')).toEqual({
      kind: 'location',
    })
  })
})

describe('helpers', () => {
  it.each([
    ['SERIALIZED_PACKAGE', true],
    ['SERIALIZED_PIECE', true],
    ['BATCH', false],
    ['FUNGIBLE', false],
    [undefined, false],
  ])('isSerialized(%s) = %s', (level, expected) => {
    expect(isSerialized(level)).toBe(expected)
  })

  it.each([
    ['A-1', ' a-1 ', true],
    ['A-1', 'A-2', false],
    ['A-1', '', false],
    [null, 'A-1', false],
  ])('sameCode(%s, %s) = %s', (a, b, expected) => {
    expect(sameCode(a, b)).toBe(expected)
  })

  it.each([
    ['AA-00-01', 'AA-00-01', true],
    ['C-AA-00-01', 'AA-00-01', true],
    [' c-aa-00-01 ', 'AA-00-01', true],
    ['LEGACY-1', 'AA-00-01', true],
    ['C-AA-00-02', 'AA-00-01', false],
    ['C-AA', 'AA-00-01', false], // whole token only
    ['', 'AA-00-01', false],
    [null, 'AA-00-01', false],
  ])('locationMatchesCode(%s) with alias list = %s', (scanned, code, expected) => {
    const location = { code, code_alias: 'C-AA-00-01, LEGACY-1' }
    expect(locationMatchesCode(location, scanned)).toBe(expected)
  })

  it('locationMatchesCode works without any alias', () => {
    expect(locationMatchesCode({ code: 'A-1' }, 'a-1')).toBe(true)
    expect(locationMatchesCode({ code: 'A-1', code_alias: '' }, 'C-A-1')).toBe(false)
  })

  it('groups stock by location, largest first, skipping items without a location', () => {
    const groups = groupByLocation([
      item({ id: 1, location: 'A-1', amount: 2 }),
      item({ id: 2, location: 'B-1', amount: 10 }),
      item({ id: 3, location: 'A-1', amount: 3 }),
      item({ id: 4, location: null, amount: 99 }),
    ])
    expect(groups.map((g) => [g.code, g.totalAmount, g.items.length])).toEqual([
      ['B-1', 10, 1],
      ['A-1', 5, 2],
    ])
  })
})
