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

export type OrdersListSortKey = 'created' | 'expedition_date' | 'code' | 'customer' | 'state'

/** Values are the backend `ORDERS_ORDERING` whitelist keys. */
export const ORDERS_LIST_SORT_OPTIONS: { value: OrdersListSortKey; label: string }[] = [
  { value: 'created', label: 'Vytvořeno' },
  { value: 'expedition_date', label: 'Expedice' },
  { value: 'code', label: 'Kód' },
  { value: 'customer', label: 'Odběratel' },
  { value: 'state', label: 'Stav' },
]

export interface OrdersListConfig {
  columns: OrdersListColumnKey[]
  limit: number
  sortBy: OrdersListSortKey
  sortDesc: boolean
}

export const DEFAULT_ORDERS_LIST_CONFIG: OrdersListConfig = {
  columns: ['code', 'state', 'customer', 'created'],
  limit: 10,
  sortBy: 'created',
  sortDesc: true,
}

export const toOrdering = (config: Pick<OrdersListConfig, 'sortBy' | 'sortDesc'>) =>
  `${config.sortDesc ? '-' : ''}${config.sortBy}`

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
    sortBy: ORDERS_LIST_SORT_OPTIONS.some((o) => o.value === value.sortBy)
      ? (value.sortBy as OrdersListSortKey)
      : DEFAULT_ORDERS_LIST_CONFIG.sortBy,
    sortDesc:
      typeof value.sortDesc === 'boolean' ? value.sortDesc : DEFAULT_ORDERS_LIST_CONFIG.sortDesc,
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
