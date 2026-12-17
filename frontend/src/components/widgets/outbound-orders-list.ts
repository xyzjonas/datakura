import type { OutboundOrderSchema } from '@/client'

export type OrdersListColumnKey =
  | 'code'
  | 'state'
  | 'customer'
  | 'externalCode'
  | 'created'
  | 'expeditionDate'

export const ORDERS_LIST_COLUMNS: { key: OrdersListColumnKey; label: string }[] = [
  { key: 'code', label: 'Kód' },
  { key: 'state', label: 'Stav' },
  { key: 'customer', label: 'Odběratel' },
  { key: 'externalCode', label: 'Externí kód' },
  { key: 'created', label: 'Vytvořeno' },
  { key: 'expeditionDate', label: 'Expedice' },
]

export const ORDERS_LIST_LIMITS = [5, 10, 20, 50]

export interface OrdersListConfig {
  columns: OrdersListColumnKey[]
  limit: number
}

export const DEFAULT_ORDERS_LIST_CONFIG: OrdersListConfig = {
  columns: ['code', 'state', 'customer', 'created'],
  limit: 10,
}

/** Stored config may be stale / hand-edited - fall back to defaults for invalid parts. */
export const normalizeOrdersListConfig = (raw: unknown): OrdersListConfig => {
  const value = (raw && typeof raw === 'object' ? raw : {}) as Partial<OrdersListConfig>
  const columns = Array.isArray(value.columns)
    ? ORDERS_LIST_COLUMNS.filter((c) => (value.columns as string[]).includes(c.key)).map(
        (c) => c.key,
      )
    : []
  return {
    columns: columns.length ? columns : [...DEFAULT_ORDERS_LIST_CONFIG.columns],
    limit: ORDERS_LIST_LIMITS.includes(value.limit as number)
      ? (value.limit as number)
      : DEFAULT_ORDERS_LIST_CONFIG.limit,
  }
}

export const formatOrderDate = (value?: string | null) =>
  value ? new Date(value).toLocaleDateString('cs-CZ') : '-'

export const orderCell = (order: OutboundOrderSchema, key: OrdersListColumnKey): string => {
  switch (key) {
    case 'code':
      return order.code
    case 'state':
      return order.state
    case 'customer':
      return order.customer?.name ?? '-'
    case 'externalCode':
      return order.external_code || '-'
    case 'created':
      return formatOrderDate(order.created)
    case 'expeditionDate':
      return formatOrderDate(order.expedition_date)
  }
}
