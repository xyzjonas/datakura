import { describe, expect, it } from 'vitest'
import {
  activeBucket,
  emptyItemsLabel,
  type ItemBucket,
  type OrderKind,
} from '../empty-items-label'

describe('emptyItemsLabel', () => {
  it.each<[OrderKind, ItemBucket | undefined, boolean, string]>([
    ['inbound', 'pending', true, 'Žádné položky k naskladnění'],
    ['inbound', 'done', true, 'Žádné hotové položky'],
    ['outbound', 'pending', true, 'Žádné položky k vychystání'],
    ['outbound', 'done', true, 'Žádné přiřazené položky'],
    ['inbound', 'pending', false, 'Žádné položky'],
    ['outbound', 'done', false, 'Žádné položky'],
    ['inbound', undefined, true, 'Žádné položky'],
    ['outbound', undefined, true, 'Žádné položky'],
  ])('%s / %s / hasItems=%s -> %s', (kind, bucket, hasItems, expected) => {
    expect(emptyItemsLabel(kind, bucket, hasItems)).toBe(expected)
  })
})

describe('activeBucket', () => {
  it.each([
    [true, false, 'pending'],
    [false, true, 'done'],
    [true, true, undefined],
    [false, false, undefined],
  ])('pending=%s done=%s -> %s', (p, d, expected) => {
    expect(activeBucket(p, d)).toBe(expected)
  })
})
