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
