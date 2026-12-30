import { keptValues } from '@/utils/margin'

/**
 * The minimum allowed profit is stored as přirážka (markup on top of the purchase price, in %).
 * Marže (share of the selling price) is just another way of expressing the very same number:
 *   marže = markup / (100 + markup), markup = marže / (100 - marže)
 */
export type ProfitBasis = 'markup' | 'margin'

/** Markup (%) -> margin (%). */
export const markupToMargin = (markup: number): number => (markup / (100 + markup)) * 100

/** Margin (%) -> markup (%); margin has to be < 100 %. */
export const marginToMarkup = (margin: number): number => (margin / (100 - margin)) * 100

// totals are displayed with 2 decimals, don't flag what only differs by float noise
const TOLERANCE = 0.005

/**
 * Selling `sellingValue` of goods bought for `purchaseValue` earns less than the minimum markup.
 * No guard (0 / unset) or no purchase price known = never below.
 */
export const isBelowMinimumProfit = (
  sellingValue: number,
  purchaseValue: number,
  minimumMarkupPercent: number | null | undefined,
): boolean => {
  if (!minimumMarkupPercent || minimumMarkupPercent <= 0 || purchaseValue <= 0) {
    return false
  }
  return sellingValue < purchaseValue * (1 + minimumMarkupPercent / 100) - TOLERANCE
}

type GuardedItem = {
  amount: number
  unit_price?: number | null
  total_price?: number | null
  pricing_details?: { avg_purchase_price?: number | null } | null
  product?: { purchase_price?: number | null }
  /** Goods taken back were not sold - there is no profit to guard. */
  is_returned?: boolean
  /** What the customer keeps of a sold row (the guard looks at that part only). */
  kept_amount?: number
  kept_total_price?: number
}

export const itemIsBelowMinimumProfit = (
  item: GuardedItem,
  minimumMarkupPercent: number | null | undefined,
): boolean => {
  if (item.is_returned) {
    return false
  }
  const purchasePrice =
    item.pricing_details?.avg_purchase_price ?? item.product?.purchase_price ?? 0
  const { amount, total } = keptValues(item)
  return isBelowMinimumProfit(Number(total), amount * purchasePrice, minimumMarkupPercent)
}

export const itemsBelowMinimumProfit = <T extends GuardedItem>(
  items: T[] | undefined,
  minimumMarkupPercent: number | null | undefined,
): T[] => (items ?? []).filter((item) => itemIsBelowMinimumProfit(item, minimumMarkupPercent))
