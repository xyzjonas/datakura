import type { BarcodeLookupResponse, ProductSchema, WarehouseItemSchema } from '@/client'
import { isSerialized, sameCode } from './scan-classifier'

/**
 * What a scanned barcode means when transferring goods:
 *  - unique: a serial piece / package - only the destination is needed
 *  - bulk: goods without direct tracking; the worker states the current location + amount.
 *    `items` is set when the lookup already knows the stock, otherwise (`product` only)
 *    the stock has to be loaded.
 */
export type TransferScan =
  | { kind: 'unknown' }
  | { kind: 'location' }
  | { kind: 'unique'; item: WarehouseItemSchema }
  | { kind: 'bulk'; label: string; product?: ProductSchema; items: WarehouseItemSchema[] }

export const classifyTransferScan = (result: BarcodeLookupResponse | null): TransferScan => {
  if (!result || !result.found) return { kind: 'unknown' }

  switch (result.entity_type) {
    case 'warehouse_item': {
      const item = result.warehouse_item
      if (!item) return { kind: 'unknown' }
      return isSerialized(item.tracking_level)
        ? { kind: 'unique', item }
        : { kind: 'bulk', label: item.product.name, product: item.product, items: [item] }
    }
    case 'batch': {
      const items = result.matching_items ?? []
      const label = result.batch?.description || items[0]?.product.name || 'Šarže'
      return { kind: 'bulk', label, product: items[0]?.product, items }
    }
    case 'product':
      return result.product
        ? { kind: 'bulk', label: result.product.name, product: result.product, items: [] }
        : { kind: 'unknown' }
    case 'location':
      return { kind: 'location' }
    default:
      return { kind: 'unknown' }
  }
}

export const itemsAtLocation = (items: WarehouseItemSchema[], code: string) =>
  items.filter((i) => sameCode(i.location?.code, code))

export const validateTransferAmount = (
  amount: number | null | undefined,
  max: number,
): string | null => {
  if (amount === null || amount === undefined || Number.isNaN(Number(amount)))
    return 'Zadejte množství'
  if (amount <= 0) return 'Množství musí být kladné'
  if (amount > max) return `Maximálně ${max}`
  return null
}

export interface OtherLocation {
  code: string
  amount: number
  unit: string
}

/**
 * Stock of the same product (and batch, when given) grouped per location,
 * without `excludeLocationCode`, sorted by location code. Items without location are ignored.
 */
export const otherLocations = (
  items: WarehouseItemSchema[],
  opts: { excludeLocationCode?: string | null; batchId?: number | null } = {},
): OtherLocation[] => {
  const perLocation = new Map<string, OtherLocation>()
  for (const item of items) {
    const code = item.location?.code
    if (!code) continue
    if (opts.excludeLocationCode && sameCode(code, opts.excludeLocationCode)) continue
    if (opts.batchId != null && item.batch?.id !== opts.batchId) continue
    const key = `${code}|${item.unit_of_measure}`
    const row = perLocation.get(key)
    if (row) row.amount += item.amount
    else perLocation.set(key, { code, amount: item.amount, unit: item.unit_of_measure })
  }
  return [...perLocation.values()].sort((a, b) => a.code.localeCompare(b.code))
}
