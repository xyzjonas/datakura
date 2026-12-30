/**
 * amount: zisk (profit, order currency)
 * percent: marže - share of the selling price left (selling 100, purchase 70 -> 30 %)
 * markupPercent: přirážka - markup on top of the purchase price (purchase 100, selling 120 -> 20 %)
 */
export type Margin = {
  amount: number
  percent: number
  markupPercent: number
}

export const calculateMargin = (sellingValue: number, purchaseValue: number): Margin => {
  const amount = sellingValue - purchaseValue
  return {
    amount,
    percent: sellingValue > 0 ? (amount / sellingValue) * 100 : 0,
    markupPercent: purchaseValue > 0 ? (amount / purchaseValue) * 100 : 0,
  }
}

type MarginItem = {
  amount: number
  unit_price?: number | null
  total_price?: number | null
  pricing_details?: { avg_purchase_price?: number | null } | null
  /** Goods taken back from the customer ("vratka"): subtracted from the totals. */
  is_returned?: boolean
  /** What the customer keeps (sold minus taken back; 0 on a returned row). */
  kept_amount?: number
  kept_total_price?: number
  kept_document_total_price?: number
}

/** +1 for sold rows, -1 for the returned ones. */
export const itemSign = (item: { is_returned?: boolean }): 1 | -1 => (item.is_returned ? -1 : 1)

type KeptSource = Omit<MarginItem, 'pricing_details'> & { document_total_price?: number }

/**
 * Values a row adds to the order totals. Rows carrying the kept values (the API) count
 * with them - sold rows are already reduced and returned rows add nothing, so nothing
 * is subtracted twice. Rows without them fall back to subtracting the returned rows.
 */
export const keptValues = (item: KeptSource) => {
  const total = item.total_price ?? item.amount * (item.unit_price ?? 0)
  if (item.kept_amount === undefined) {
    const sign = itemSign(item)
    return {
      amount: sign * item.amount,
      total: sign * total,
      documentTotal: sign * (item.document_total_price ?? total),
    }
  }
  return {
    amount: item.kept_amount,
    total: item.kept_total_price ?? 0,
    documentTotal: item.kept_document_total_price ?? item.kept_total_price ?? 0,
  }
}

export type OrderMarginSummary = Margin & {
  sellingValue: number
  purchaseValue: number
}

/** Order level summary; null when no item carries purchase price info. */
export const calculateOrderMargin = (items?: MarginItem[]): OrderMarginSummary | null => {
  const priced = (items ?? []).filter((item) => item.pricing_details?.avg_purchase_price != null)
  if (!priced.length) {
    return null
  }
  // returned rows are subtracted - neither their value nor their profit counts
  const sellingValue = priced.reduce((sum, item) => sum + keptValues(item).total, 0)
  const purchaseValue = priced.reduce(
    (sum, item) => sum + keptValues(item).amount * (item.pricing_details?.avg_purchase_price ?? 0),
    0,
  )
  return { sellingValue, purchaseValue, ...calculateMargin(sellingValue, purchaseValue) }
}

/** Zisk (profit) in currency units, signed. */
export const formatMargin = (margin: Margin): string => {
  const sign = margin.amount >= 0 ? '+' : ''
  return `${sign}${margin.amount.toFixed(2)}`
}

export const formatMarginPercent = (margin: Margin): string => {
  const sign = margin.percent >= 0 ? '+' : ''
  return `${sign}${margin.percent.toFixed(1)}%`
}

export const formatMarkupPercent = (margin: Margin): string => {
  const sign = margin.markupPercent >= 0 ? '+' : ''
  return `${sign}${margin.markupPercent.toFixed(1)}%`
}
