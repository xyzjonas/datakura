import type { BarcodeLookupResponse, TrackingLevel, WarehouseItemSchema } from '@/client'

export const isSerialized = (level: TrackingLevel | string | undefined | null): boolean =>
  level === 'SERIALIZED_PACKAGE' || level === 'SERIALIZED_PIECE'

/** Case-insensitive, whitespace tolerant comparison of scanned location codes. */
export const sameCode = (a: string | null | undefined, b: string | null | undefined): boolean =>
  !!a && !!b && a.trim().toLowerCase() === b.trim().toLowerCase()

/** Alternative (legacy) codes of a location - `code_alias` is comma / space separated. */
export const locationAliases = (alias: string | null | undefined): string[] =>
  (alias ?? '').split(/[,\s]+/).filter(Boolean)

/** Does the scanned / typed text identify the location - by its code or any of its aliases. */
export const locationMatchesCode = (
  location: { code: string; code_alias?: string | null },
  scanned: string | null | undefined,
): boolean =>
  sameCode(location.code, scanned) ||
  locationAliases(location.code_alias).some((alias) => sameCode(alias, scanned))

/**
 * What a barcode scanned while picking for ONE specific product means.
 *
 *  - unknown: the code is not in the system at all
 *  - wrong-product: the code belongs to something else than the requested product
 *  - location: a location was scanned where a product was expected
 *  - serialized: a unique item (serial piece / package) - picking is confirmed right away
 *  - bulk: goods without direct tracking (fungible / batch / the product itself) - the worker
 *    has to scan the location they are at and enter the amount
 */
export type PickScan =
  | { kind: 'unknown' }
  | { kind: 'wrong-product' }
  | { kind: 'location' }
  | { kind: 'serialized'; item: WarehouseItemSchema }
  | { kind: 'bulk' }

export const classifyPickScan = (
  result: BarcodeLookupResponse | null,
  productCode: string,
): PickScan => {
  if (!result || !result.found) return { kind: 'unknown' }

  switch (result.entity_type) {
    case 'warehouse_item': {
      const item = result.warehouse_item
      if (!item) return { kind: 'unknown' }
      if (item.product.code !== productCode) return { kind: 'wrong-product' }
      return isSerialized(item.tracking_level) ? { kind: 'serialized', item } : { kind: 'bulk' }
    }
    case 'product':
      return result.product?.code === productCode ? { kind: 'bulk' } : { kind: 'wrong-product' }
    case 'batch':
      // the backend narrows the batch's items to the requested product
      return (result.matching_items ?? []).some((i) => i.product.code === productCode)
        ? { kind: 'bulk' }
        : { kind: 'wrong-product' }
    case 'location':
      return { kind: 'location' }
    default:
      return { kind: 'unknown' }
  }
}

export type LocationGroup = {
  code: string
  warehouseName: string
  isPutaway: boolean
  totalAmount: number
  unit: string
  items: WarehouseItemSchema[]
}

/** Groups stock by location (largest stock first) - "where is it already?" */
export const groupByLocation = (items: WarehouseItemSchema[]): LocationGroup[] => {
  const map = new Map<string, LocationGroup>()
  for (const item of items) {
    if (!item.location) continue
    const group = map.get(item.location.code) ?? {
      code: item.location.code,
      warehouseName: item.location.warehouse_name,
      isPutaway: item.location.is_putaway,
      totalAmount: 0,
      unit: item.unit_of_measure,
      items: [],
    }
    group.totalAmount += item.amount
    group.items.push(item)
    map.set(item.location.code, group)
  }
  return [...map.values()].sort((a, b) => b.totalAmount - a.totalAmount)
}
