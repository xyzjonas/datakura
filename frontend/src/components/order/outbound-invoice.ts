import type { OutboundInvoiceCreateSchema, OutboundOrderSchema } from '@/client'

type InvoiceSelectionReason =
  | 'already-invoiced'
  | 'cancelled'
  | 'warehouse-not-completed'
  | 'different-customer'
  | 'different-currency'

const toIsoDate = (date: Date) => date.toISOString().split('T')[0]

const addDays = (date: Date, days: number) => {
  const next = new Date(date)
  next.setDate(next.getDate() + days)
  return next
}

const hasCompletedWarehouseOrder = (order: OutboundOrderSchema) => {
  // cancelled V never block invoicing (mirrors the backend rule)
  const warehouseOrders = (order.warehouse_orders ?? []).filter(
    (warehouseOrder) => warehouseOrder.state !== 'cancelled',
  )
  return (
    warehouseOrders.length > 0 &&
    warehouseOrders.every((warehouseOrder) => warehouseOrder.state === 'completed')
  )
}

export const getOutboundInvoiceSelectionBlockReason = (
  order: OutboundOrderSchema,
  anchorOrder?: OutboundOrderSchema,
): InvoiceSelectionReason | null => {
  if (order.invoice) {
    return 'already-invoiced'
  }

  if (order.state === 'cancelled') {
    return 'cancelled'
  }

  if (!hasCompletedWarehouseOrder(order)) {
    return 'warehouse-not-completed'
  }

  if (!anchorOrder) {
    return null
  }

  if (anchorOrder.customer.code !== order.customer.code) {
    return 'different-customer'
  }

  if (anchorOrder.document_currency !== order.document_currency) {
    return 'different-currency'
  }

  return null
}

export const canGroupOutboundOrderForInvoice = (
  order: OutboundOrderSchema,
  anchorOrder?: OutboundOrderSchema,
) => getOutboundInvoiceSelectionBlockReason(order, anchorOrder) === null

export const getSelectableOutboundOrders = (
  orders: OutboundOrderSchema[],
  anchor?: OutboundOrderSchema,
): { anchor?: OutboundOrderSchema; selectable: OutboundOrderSchema[] } => {
  const resolvedAnchor = anchor ?? orders.find((order) => canGroupOutboundOrderForInvoice(order))
  if (!resolvedAnchor) {
    return { anchor: undefined, selectable: [] }
  }

  return {
    anchor: resolvedAnchor,
    selectable: orders.filter((order) => canGroupOutboundOrderForInvoice(order, resolvedAnchor)),
  }
}

const toLocalIsoDate = (date: Date) =>
  [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-')

/** DUZP default: day the last (non-cancelled) výdejka was completed, else today. */
export const getDefaultTaxableSupplyDate = (selectedOrders: OutboundOrderSchema[]): string => {
  const completed = selectedOrders
    .flatMap((order) => order.warehouse_orders ?? [])
    .filter((wo) => wo.state === 'completed' && wo.completed_date)
    .map((wo) => new Date(wo.completed_date as string))
    .filter((date) => !Number.isNaN(date.getTime()))
  if (!completed.length) {
    return toLocalIsoDate(new Date())
  }
  return toLocalIsoDate(new Date(Math.max(...completed.map((date) => date.getTime()))))
}

export const createDefaultOutboundInvoiceForm = (
  selectedOrders: OutboundOrderSchema[],
): OutboundInvoiceCreateSchema => {
  const today = new Date()
  const dueDays = selectedOrders[0]?.customer.invoice_due_days ?? 14

  return {
    order_codes: selectedOrders.map((order) => order.code),
    issued_date: toIsoDate(today),
    due_date: toIsoDate(addDays(today, dueDays)),
    payment_method_name: selectedOrders[0]?.customer.default_payment_method?.name ?? undefined,
    bank_account_id: selectedOrders[0]?.customer.default_payment_method?.bank_account_id ?? null,
    taxable_supply_date: getDefaultTaxableSupplyDate(selectedOrders),
    external_code: selectedOrders.map((order) => order.external_code?.trim()).find(Boolean),
    note: undefined,
    codes: selectedOrders.map((order) => order.code).join(', '),
  }
}

export const outboundInvoiceSelectionReasonLabel: Record<InvoiceSelectionReason, string> = {
  'already-invoiced': 'Objednavka uz ma pripojenou fakturu.',
  cancelled: 'Zrusenou objednavku nelze fakturovat.',
  'warehouse-not-completed': 'Fakturu lze vytvorit az po dokonceni vydejky.',
  'different-customer': 'Do jedne faktury lze vybrat jen objednavky stejneho odberatele.',
  'different-currency': 'Do jedne faktury lze vybrat jen objednavky ve stejne mene.',
}
