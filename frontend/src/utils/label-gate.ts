import type { InboundWarehouseOrderSchema, LabelGate } from '@/client'

/** receipts of production requests are labelled apart from the regular ones */
export const receiptGateOf = (order: Pick<InboundWarehouseOrderSchema, 'order'>): LabelGate =>
  order.order.type === 'Manufacturing' ? 'production_receipt' : 'goods_receipt'
